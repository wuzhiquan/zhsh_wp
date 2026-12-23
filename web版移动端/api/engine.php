<?php
// ============================================================
// 核心引擎：从原 Python 版 1:1 移植
// 纯 HTTP 请求 + 正则解析，无数据库、不落盘
// ============================================================

function ua_headers() {
    return array(
        'User-Agent: ' . UA,
        'Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    );
}

/** 发一次 HTTP 请求（GET 或 POST），返回 ['body'=>string,'header'=>string] */
function http_request($url, $post = null, $referer = null, $timeout = 20, $depth = 0) {
    // 与 PC 端出网闸门一致: 限制最小请求间隔, 避免赠送链路连续请求被判防刷
    static $lastReq = 0;
    $now = microtime(true);
    $gap = $now - $lastReq;
    if ($lastReq && $gap < 0.05) usleep((int)(($lastReq + 0.05 - $now) * 1000000));
    $lastReq = microtime(true);

    // 用 HEADERFUNCTION 只保留最后一次响应的头, 保证跟随 302 后 header/body 拆分准确
    $respHeaders = array();
    $ch = curl_init();
    curl_setopt($ch, CURLOPT_URL, $url);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_HEADER, false);
    curl_setopt($ch, CURLOPT_HEADERFUNCTION, function($ch, $line) use (&$respHeaders) {
        if (stripos($line, 'HTTP/') === 0) $respHeaders = array();
        $respHeaders[] = $line;
        return strlen($line);
    });
    curl_setopt($ch, CURLOPT_ENCODING, '');   // 自动处理 gzip, 避免压缩正文解析失败
    curl_setopt($ch, CURLOPT_HTTPHEADER, ua_headers());
    curl_setopt($ch, CURLOPT_TIMEOUT, $timeout);
    curl_setopt($ch, CURLOPT_SSL_VERIFYPEER, false);
    curl_setopt($ch, CURLOPT_SSL_VERIFYHOST, false);
    // 关键: 游戏站搜索提交/部分页面跳转返回 302, 必须跟随(与 PC 端 requests 默认行为一致)
    curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
    curl_setopt($ch, CURLOPT_MAXREDIRS, 5);
    if ($post !== null) {
        curl_setopt($ch, CURLOPT_POST, true);
        // $post 为 array 时 curl 自动 urlencode（POST 表单）
        curl_setopt($ch, CURLOPT_POSTFIELDS, $post);
    }
    if ($referer) {
        curl_setopt($ch, CURLOPT_REFERER, $referer);
    }
    $body = curl_exec($ch);
    $status = (int)curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $redirectUrl = (string)curl_getinfo($ch, CURLINFO_REDIRECT_URL);
    curl_close($ch);
    if ($body === false) return array('body' => '', 'header' => '', 'status' => 0);
    // 部分主机 open_basedir 会禁用 CURLOPT_FOLLOWLOCATION, 手动跟随一次作兜底
    if ($status >= 300 && $status < 400 && $redirectUrl !== '' && $depth < 5) {
        return http_request($redirectUrl, null, $url, $timeout, $depth + 1);
    }
    return array('header' => implode('', $respHeaders), 'body' => $body, 'status' => $status);
}

/** 解码页面：按 charset 声明 → UTF-8 → GB18030 启发式（对应原 decode_page） */
function decode_page($body, $header, $strip = true) {
    $enc = '';
    if (preg_match('/charset\s*=\s*["\']?\s*([\w\-]+)/i', $header, $m)) {
        $enc = strtoupper(trim($m[1]));
    }
    $cands = array();
    if ($enc) $cands[] = $enc;
    $cands[] = 'UTF-8';
    $cands[] = 'GB18030';
    $out = null;
    foreach ($cands as $e) {
        if ($e === 'UTF-8' || $e === 'UTF8') {
            if (mb_check_encoding($body, 'UTF-8')) { $out = $body; break; }
        } else {
            $conv = @mb_convert_encoding($body, 'UTF-8', $e);
            if ($conv !== false) { $out = $conv; break; }
        }
    }
    if ($out === null) $out = mb_convert_encoding($body, 'UTF-8', 'UTF-8');
    return $strip ? strip_broadcast($out) : $out;
}

function strip_broadcast($s) {
    return preg_replace('/<div\s+id\s*=[\'"]top[\'"][^>]*>.*?<\/div>/is', ' ', $s);
}
function strip_tags_ex($s) {
    $s = preg_replace('/<(script|style)\b[^>]*>.*?<\/\1>/is', ' ', $s);
    $s = preg_replace('/<[^>]+>/', ' ', $s);
    $s = html_entity_decode($s, ENT_QUOTES | ENT_HTML5, 'UTF-8');
    return preg_replace('/\s+/', ' ', $s);
}
function strip_html($s) {
    return trim(preg_replace('/<[^>]+>/', '', $s));
}
function page_text($s) {
    $s = preg_replace('/<(script|style)\b[^>]*>.*?<\/\1>/is', ' ', $s);
    return trim(preg_replace('/\s+/', ' ', preg_replace('/<[^>]+>/', ' ', $s)));
}

/** 取页面里所有 <a href=...>文本</a>，返回 [[text,href],...]（对应 _anchor_pairs） */
function anchor_pairs($page) {
    $out = array();
    if (!preg_match_all('/<a\b[^>]*?\bhref\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))[^>]*>(.*?)<\/a>/is', $page, $ms, PREG_SET_ORDER)) {
        return $out;
    }
    foreach ($ms as $m) {
        $href = trim($m[1] !== '' ? $m[1] : ($m[2] !== '' ? $m[2] : $m[3]));
        $txt = trim(strip_tags_ex($m[4]));
        if ($href !== '' && $txt !== '') $out[] = array($txt, $href);
    }
    return $out;
}

function resolve_url($href) {
    if (!$href) return BASE_PATH;
    if (strpos($href, 'http://') === 0 || strpos($href, 'https://') === 0) return $href;
    if (strpos($href, '?') === 0) return BASE_PATH . $href;
    if (strpos($href, '/') === 0) return HOST . $href;
    return BASE_PATH . $href;
}

function is_throttled($page) {
    return (strpos($page, '战斗机') !== false) || (strpos($page, '反应不过来') !== false);
}

function find_exact_anchor($page, $text) {
    foreach (anchor_pairs($page) as $p) {
        if (trim($p[0]) === $text) return array($text, $p[1]);
    }
    return null;
}

/** fetch：请求 + 解码（对应原 fetch） */
function fetch_page($url, $post = null, $referer = null) {
    $r = http_request($url, $post, $referer);
    return decode_page($r['body'], $r['header']);
}

/** 从任意游戏页导航到【我的背包】（对应 reach_bag） */
function reach_bag($url) {
    $p = fetch_page($url);
    for ($i = 0; $i < 5; $i++) {
        if (strpos($p, '我的背包') !== false) return $p;
        $a = find_exact_anchor($p, '物品');
        if ($a) {
            $p2 = fetch_page(resolve_url($a[1]));
            if (strpos($p2, '我的背包') !== false) return $p2;
            $p = $p2;
        }
        $back = find_exact_anchor($p, '返回游戏');
        if (!$back) $back = find_exact_anchor($p, '返回');
        if (!$back) break;
        $p = fetch_page(resolve_url($back[1]));
    }
    return (strpos($p, '我的背包') !== false) ? $p : null;
}

/** 解析 负重 / 银贝 / 铜贝（对应 bag_meta） */
function bag_meta($page) {
    $t = page_text($page);
    $num = function ($x) { return (int)str_replace(array(',', '，'), '', $x); };
    $w = array(); $s = array(); $c = array();
    preg_match('/负重\s*[:：]\s*([\d,，]+)\s*\/\s*([\d,，]+)/u', $t, $w);
    preg_match('/银贝\s*[:：]\s*([\d,，]+)/u', $t, $s);
    preg_match('/铜贝\s*[:：]\s*([\d,，]+)/u', $t, $c);
    return array(
        'weight_cur' => isset($w[1]) ? $num($w[1]) : null,
        'weight_max' => isset($w[2]) ? $num($w[2]) : null,
        'silver' => isset($s[1]) ? $num($s[1]) : null,
        'copper' => isset($c[1]) ? $num($c[1]) : null,
    );
}

/** 取页签链接（对应 bag_tabs） */
function bag_tabs($page) {
    $out = array();
    if (!preg_match('/【([^【】]*)】/s', $page, $m)) return $out;
    $seg = $m[1];
    if (strpos($seg, '药品') !== false && strpos($seg, '宝石') !== false) {
        foreach (anchor_pairs($seg) as $p) {
            if (in_array($p[0], array('装备', '道具', '药品', '宝石', '时装', '羽翼', '卡片'), true)) {
                $out[$p[0]] = $p[1];
            }
        }
    }
    return $out;
}

/** 解析当前页物品行（对应 bag_items） */
function bag_items($page) {
    if (!preg_match('/【([^【】]*药品[^【】]*)】/s', $page, $m, PREG_OFFSET_CAPTURE)) return array();
    $start = $m[0][1] + strlen($m[0][0]);
    $rest = substr($page, $start);
    $em = null;
    preg_match('/(下一页|<form|跳转到第)/', $rest, $em, PREG_OFFSET_CAPTURE);
    $seg = $em ? substr($rest, 0, $em[0][1]) : substr($rest, 0, 10000);
    $out = array();
    $nav = array('上一页', '下一页', '返回上页', '返回游戏', '返回', '跳转', '跳转到第', '确定', '首页', '末页', '重置', '提交');
    foreach (anchor_pairs($seg) as $p) {
        $t = trim($p[0]);
        if ($t === '' || in_array($t, $nav, true)) continue;
        if (preg_match('/^(.*?)[x×](\d+)$/u', $t, $mm)) {
            $out[] = array('name' => trim($mm[1]), 'qty' => (int)$mm[2]);
        } else {
            $out[] = array('name' => $t, 'qty' => 1);
        }
    }
    return $out;
}

function bag_next($page) {
    $a = find_exact_anchor($page, '下一页');
    return $a ? $a[1] : null;
}

function bag_pages($page) {
    if (preg_match('/\((\d+)\s*\/\s*(\d+)\)/', $page, $m)) {
        return array((int)$m[1], (int)$m[2]);
    }
    return array(1, 1);
}

/** 读一个账号完整背包（对应 read_bag） */
function read_bag($url) {
    $page = reach_bag($url);
    if ($page === null) throw new Exception('无法进入【我的背包】页，请确认用户URL有效');
    $meta = bag_meta($page);
    $tabs = array();
    foreach (array('道具', '药品', '宝石') as $tab) {
        $links = bag_tabs($page);
        $href = isset($links[$tab]) ? $links[$tab] : null;
        $tp = $href ? fetch_page(resolve_url($href)) : $page;
        $items = array();
        $seen = array();
        $pg = bag_pages($tp);
        $total = $pg[1];
        for ($i = 0; $i < 300; $i++) {
            foreach (bag_items($tp) as $it) $items[] = $it;
            $nxt = bag_next($tp);
            if (!$nxt || in_array($nxt, $seen, true)) break;
            $seen[] = $nxt;
            $tp = fetch_page(resolve_url($nxt));
        }
        $tabs[$tab] = $items;
        $page = $tp;
        usleep(20000); // 轻微节流，保护游戏服务器
    }
    return array(
        'meta' => $meta,
        'tabs' => $tabs,
        'time' => date('Y-m-d H:i:s'),
    );
}

/** 识别角色名（对应 RoleIdentify）：从任意页 BFS 找"昵称:<a>xxx</a>" */
function identify_role($url) {
    $nameRe = '/昵称[：:]*\s*<a[^>]*>([^<]+)<\/a>/i';
    $navOrder = array('状态', '返回游戏', '城内地图', '帮助', '物品', '装备', '聊天', '排行', '军团', '好友', '宠物', '队伍', '任务');
    $seen = array();
    $queue = array(array($url, 0));
    $reqs = 0;
    $name = '';
    while ($queue && $reqs < 8 && $name === '') {
        $item = array_shift($queue);
        $u = $item[0]; $depth = $item[1];
        if (in_array($u, $seen, true)) continue;
        $seen[] = $u;
        $reqs++;
        $page = fetch_page($u);
        if (preg_match($nameRe, $page, $m)) {
            $nm = trim(strip_tags_ex($m[1]));
            if ($nm !== '' && strpos($nm, '昵称') === false) $name = $nm;
        }
        if ($name !== '' || $depth >= 3) continue;
        $found = array();
        foreach (anchor_pairs($page) as $p) {
            if (in_array($p[0], $navOrder, true) && !isset($found[$p[0]])) $found[$p[0]] = $p[1];
        }
        foreach ($navOrder as $t) {
            if (isset($found[$t])) $queue[] = array(resolve_url($found[$t]), $depth + 1);
        }
    }
    if ($name === '') throw new Exception('没识别到角色名，请确认这个URL能打开游戏页面');
    return $name;
}

// ============ 赠送链路 ============

class GiftResult extends Exception {}

function bad_page($page) {
    return is_throttled($page) || strpos($page, '网络异常') !== false || strpos($page, '正在授权') !== false;
}

/** 赠送用请求：重试 + 递增退避 + 解码（对应 gfetch） */
function gfetch($url, $post = null, $referer = null, $tries = 4, &$lastStatus = 0) {
    $last = '';
    for ($i = 0; $i < $tries; $i++) {
        $r = http_request($url, $post, $referer, 15);
        $last = decode_page($r['body'], $r['header']);
        $lastStatus = isset($r['status']) ? $r['status'] : 0;
        if (bad_page($last) || trim($last) === '' || strlen($r['body']) === 0) {
            // 短退避, 兼顾防刷与响应速度, 避免前端长时间 pending
            $wait = min(0.6 + $i * 0.4, 1.8);
            usleep((int)($wait * 1000000));
            continue;
        }
        return $last;
    }
    return $last;
}

/** 回到游戏首页（对应 _follow_home） */
function follow_home($url) {
    $p = gfetch($url);
    for ($i = 0; $i < 6; $i++) {
        $t = page_text($p);
        if (strpos($t, '好友') !== false && strpos($t, '背包') !== false && strpos($t, '状态') !== false) return $p;
        $nxt = null;
        foreach (array('取消自动攻击', '返回游戏', '返回') as $kw) {
            $a = find_exact_anchor($p, $kw);
            if ($a) { $nxt = $a[1]; break; }
        }
        if (!$nxt) break;
        $p = gfetch(resolve_url($nxt));
    }
    return $p;
}

function attr_of($tag, $key) {
    if (preg_match('/\b' . preg_quote($key, '/') . '\s*=\s*"(.*?)"/i', $tag, $m)) return $m[1];
    if (preg_match('/\b' . preg_quote($key, '/') . '\s*=\s*\'(.*?)\'/i', $tag, $m)) return $m[1];
    if (preg_match('/\b' . preg_quote($key, '/') . '\s*=\s*([^\s>]+)/i', $tag, $m)) return $m[1];
    return '';
}

/** 抽表单字段（对应 _form_fields） */
function form_fields($formHtml) {
    $out = array();
    if (!preg_match_all('/<input\b[^>]*>/i', $formHtml, $ms)) return $out;
    foreach ($ms[0] as $tag) {
        $nm = attr_of($tag, 'name');
        if ($nm !== '') $out[$nm] = attr_of($tag, 'value');
    }
    return $out;
}

function find_player_link($page, $target) {
    $want = trim($target);
    if ($want === '') return null;
    $cands = anchor_pairs($page);
    // 1) 精确 / 带等级括号前缀(与 PC 口径一致, 避免误点其他玩家)
    foreach ($cands as $p) {
        $t = trim($p[0]);
        if ($t === $want || strpos($t, $want . '(') === 0 || strpos($t, $want . '（') === 0) {
            return array('text' => $t, 'href' => $p[1]);
        }
    }
    // 2) 忽略空白后再匹配一次, 兼容结果页排版/空白差异
    $norm = preg_replace('/\s+/u', '', $want);
    foreach ($cands as $p) {
        $t = preg_replace('/\s+/u', '', trim($p[0]));
        if ($t === $norm || strpos($t, $norm . '(') === 0 || strpos($t, $norm . '（') === 0) {
            return array('text' => trim($p[0]), 'href' => $p[1]);
        }
    }
    return null;
}

/** 赠送物品页：返回 [[物品名, 赠送链接或null]]（对应 _gift_item_rows） */
function gift_item_rows($page) {
    $anc = anchor_pairs($page);
    $rows = array();
    $skip = array('道具', '药品', '装备', '下一页', '上一页', '返回上页', '返回游戏', '跳转');
    for ($i = 0; $i < count($anc); $i++) {
        $t = trim($anc[$i][0]);
        if ($t === '' || $t === '[赠送]' || in_array($t, $skip, true)) continue;
        if (preg_match('/^(.*?)[x×]\d+$/u', $t, $nm)) $name = trim($nm[1]);
        else $name = $t;
        if ($name === '') continue;
        $gift = null;
        if ($i + 1 < count($anc) && trim($anc[$i + 1][0]) === '[赠送]') $gift = $anc[$i + 1][1];
        $rows[] = array($name, $gift);
    }
    return $rows;
}

/** 执行完整赠送链路（对应 do_gift）。成功返回 null；失败抛 GiftResult */
function do_gift($senderUrl, $target, $itemName, $category, $qty, &$logs) {
    $logs[] = '进入游戏首页…';
    $p = follow_home($senderUrl);

    $logs[] = '打开好友列表…';
    $a = find_exact_anchor($p, '好友');
    if (!$a) throw new GiftResult('未找到【好友】入口');
    $p = gfetch(resolve_url($a[1]), null, $senderUrl);

    $logs[] = '查找玩家：' . $target;
    $a = find_exact_anchor($p, '查找玩家');
    if (!$a) throw new GiftResult('未找到【查找玩家】入口');
    $findUrl = resolve_url($a[1]);
    $pf = gfetch($findUrl, null, $findUrl);
    if (bad_page($pf)) throw new GiftResult('打开查找玩家页时被游戏站限流，请稍后重试');
    if (!preg_match('/<form\b[^>]*>(.*?)<\/form>/is', $pf, $fm)) throw new GiftResult('查找玩家页没有搜索表单');
    $fields = form_fields($fm[1]);
    $fields['name'] = $target;
    // 显式指定分隔符 '&', 避免主机 php.ini 的 arg_separator.output 为 '&amp;' 导致参数丢失
    $st = 0;
    $res = gfetch(BASE_PATH . '?' . http_build_query($fields, '', '&'), null, $findUrl, 4, $st);
    if (bad_page($res)) throw new GiftResult('查找玩家时被游戏站限流，请稍后重试（HTTP ' . $st . '）');
    $pa = find_player_link($res, $target);
    if (!$pa && !bad_page($res)) {
        // 搜索表单的 sid/pwd 有时效: 若首轮无结果, 稍候重新打开表单再搜一次
        usleep(300000);
        $pf2 = gfetch($findUrl, null, $findUrl);
        if (preg_match('/<form\b[^>]*>(.*?)<\/form>/is', $pf2, $fm2)) {
            $f2 = form_fields($fm2[1]);
            $f2['name'] = $target;
            $res2 = gfetch(BASE_PATH . '?' . http_build_query($f2, '', '&'), null, $findUrl);
            if (!bad_page($res2)) {
                $pa = find_player_link($res2, $target);
                if ($pa) $res = $res2;
            }
        }
    }
    if (!$pa) {
        if (bad_page($res) || trim($res) === '') {
            throw new GiftResult('查找玩家时被游戏站限流或返回空页，请稍后重试（HTTP ' . $st . '，响应 ' . strlen($res) . ' 字节）');
        }
        $snippet = mb_substr(preg_replace('/\s+/', ' ', page_text($res)), 0, 160, 'UTF-8');
        $links = array();
        foreach (anchor_pairs($res) as $p) {
            $links[] = $p[0];
            if (count($links) >= 8) break;
        }
        $diag = '搜索页：' . ($snippet ? $snippet : '(空文本)')
              . '；链接：' . implode(' / ', $links);
        throw new GiftResult('未搜索到玩家「' . $target . '」（' . $diag . '）');
    }

    $logs[] = '打开 ' . $target . ' 的资料页…';
    $pd = gfetch(resolve_url($pa['href']), null, $findUrl);
    $a = find_exact_anchor($pd, '赠送物品');
    if (!$a) throw new GiftResult('该玩家页没有【赠送物品】入口');
    $pg = gfetch(resolve_url($a[1]), null, resolve_url($pa['href']));

    $logs[] = '切换到【' . $category . '】分类查找…';
    $a = find_exact_anchor($pg, $category);
    if (!$a) throw new GiftResult('赠送页没有【' . $category . '】分类');
    $tabUrl = resolve_url($a[1]);
    $pt = gfetch($tabUrl, null, resolve_url($pa['href']));

    $giftHref = null;
    $notGiftable = false;
    $seen = array();
    $ptUrl = $tabUrl;
    for ($i = 0; $i < 200; $i++) {
        foreach (gift_item_rows($pt) as $row) {
            if ($row[0] === $itemName) {
                if ($row[1] === null) $notGiftable = true;
                else $giftHref = $row[1];
                break;
            }
        }
        if ($giftHref !== null || $notGiftable) break;
        $nxt = find_exact_anchor($pt, '下一页');
        if (!$nxt || in_array($nxt[1], $seen, true)) break;
        $seen[] = $nxt[1];
        $ptUrl = resolve_url($nxt[1]);
        $pt = gfetch($ptUrl, null, $ptUrl);
    }
    if ($notGiftable && $giftHref === null) throw new GiftResult('此物品无法赠送');
    if ($giftHref === null) throw new GiftResult('未找到物品「' . $itemName . '」');

    $logs[] = '打开赠送确认页…';
    $confirmUrl = resolve_url($giftHref);
    $pc = gfetch($confirmUrl, null, $ptUrl);
    $realItem = '';
    if (preg_match('/名称\s*[:：]\s*([^<\r\n]+)/u', $pc, $nm)) $realItem = trim(strip_tags_ex($nm[1]));
    if ($realItem !== $itemName) throw new GiftResult('物品不符：确认页是「' . ($realItem ?: '未知') . '」，不是「' . $itemName . '」，赠送失败');
    $recv = '';
    if (preg_match('/赠送给\s*[:：]\s*<a[^>]*>([^<]+)<\/a>/u', $pc, $mm)) $recv = trim(strip_tags_ex($mm[1]));
    if ($recv !== $target) throw new GiftResult('赠送人不是' . $target . '，赠送失败');

    if (!preg_match('/<form\b[^>]*>(.*?)<\/form>/is', $pc, $fm)) throw new GiftResult('赠送确认页没有提交表单');
    $fields = form_fields($fm[1]);
    $qtyField = null;
    if (preg_match_all('/<input\b[^>]*>/i', $fm[1], $ims)) {
        foreach ($ims[0] as $tag) {
            if (preg_match('/type\s*=\s*["\']?number/i', $tag)) { $qtyField = attr_of($tag, 'name'); break; }
        }
    }
    if (!$qtyField) $qtyField = (isset($fields['lx']) && $fields['lx'] === 'dj') ? 'djcount' : 'ypcount';
    $fields[$qtyField] = (string)(int)$qty;
    $logs[] = '提交赠送 ' . $itemName . ' ×' . $qty . ' → ' . $target . '…';
    $base = explode('?', $confirmUrl);
    $submitUrl = $base[0] . '?' . http_build_query($fields);
    $r = http_request($submitUrl, null, $confirmUrl);
    $pr = decode_page($r['body'], $r['header']);
    $txt = page_text($pr);
    if (strpos($txt, '负重不足') !== false) throw new GiftResult('好友负重不足，赠送失败');
    if (bad_page($pr)) throw new GiftResult('赠送提交失败(网络异常)，请稍后重试');
    return null;
}
