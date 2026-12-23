<?php
// ============================================================
// 账号物品整理 · Web 移动端 API 入口
// 无数据库、不落盘。请求体用 RSA 公钥加密，服务器私钥解密。
// 校验：时间戳窗口(防重放) + HMAC 签名(防篡改，含 nonce)
// ============================================================
declare(strict_types=1);
error_reporting(0);
header('Content-Type: application/json; charset=utf-8');
header('X-Content-Type-Options: nosniff');

// 致命错误兜底：把 PHP 致命错误转成 JSON 返回，避免空响应导致前端 JSON 解析失败
register_shutdown_function(function () {
    $e = error_get_last();
    if ($e && in_array($e['type'], array(E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR), true)) {
        if (!headers_sent()) header('Content-Type: application/json; charset=utf-8');
        echo json_encode(array(
            'code' => 500,
            'msg' => 'PHP错误：' . $e['message'] . '（' . basename($e['file']) . ' 第' . $e['line'] . '行）'
        ), JSON_UNESCAPED_UNICODE);
    }
});

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/engine.php';

// HMAC 完整性密钥（见 config.php）：前端内置同一值，仅防篡改；保密由 RSA 承担。

function out($code, $msg, $extra = array()) {
    $r = array_merge(array('code' => $code, 'msg' => $msg), $extra);
    echo json_encode($r, JSON_UNESCAPED_UNICODE);
    exit;
}

// 只允许 POST
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    out(405, '仅允许 POST 请求');
}

$raw = file_get_contents('php://input');
$data = json_decode($raw, true);
if (!is_array($data)) out(400, '请求格式错误');

// ---------- 1. 时间戳窗口校验（防重放）----------
$ts = isset($data['ts']) ? (int)$data['ts'] : 0;
$now = time();
if ($ts <= 0 || abs($now - $ts) > TS_WINDOW) {
    out(403, '请求已过期，请检查设备时间');
}

// ---------- 2. 混合解密（RSA 解 AES 密钥 → AES-256-CBC 解载荷）----------
// 前端: 随机 AES-256 key + IV，AES 加密 JSON 载荷，RSA-OAEP 加密 AES key。
// 这样请求体可任意长度；令牌全程密文，抓包也无法还原。
$ek = isset($data['ek']) ? $data['ek'] : '';   // RSA 加密后的 AES key(base64)
$iv = isset($data['iv']) ? $data['iv'] : '';   // IV(base64,16字节)
$ct = isset($data['ct']) ? $data['ct'] : '';   // AES 加密后的载荷(base64)
if ($ek === '' || $iv === '' || $ct === '') out(400, '缺少加密载荷');

$privKey = openssl_pkey_get_private(RSA_PRIVATE);
if (!$privKey) out(500, '服务器密钥配置错误');

$ekBin = base64_decode($ek, true);
$ivBin = base64_decode($iv, true);
$ctBin = base64_decode($ct, true);
if ($ekBin === false || $ivBin === false || $ctBin === false || strlen($ivBin) !== 16) {
    out(400, '密文格式错误');
}

$aesKey = '';
$ok = openssl_private_decrypt($ekBin, $aesKey, $privKey, OPENSSL_PKCS1_OAEP_PADDING);
if (!$ok || $aesKey === false) out(400, '密钥解密失败，请确认使用最新公钥');

$plain = openssl_decrypt($ctBin, 'aes-256-cbc', $aesKey, OPENSSL_RAW_DATA, $ivBin);
if ($plain === false) out(400, '载荷解密失败');

$payload = json_decode($plain, true);
if (!is_array($payload)) out(400, '载荷格式错误');

// ---------- 3. 签名完整性校验（含 nonce，防篡改）----------
// 签名 = HMAC_SHA256( secret, action|url|ts|nonce|extras )
$sig = isset($data['sig']) ? $data['sig'] : '';
$action = isset($payload['a']) ? $payload['a'] : '';
$url = isset($payload['u']) ? $payload['u'] : '';
$nonce = isset($payload['n']) ? $payload['n'] : '';
$extras = isset($payload['x']) ? $payload['x'] : array();

$signStr = $action . '|' . $url . '|' . $ts . '|' . $nonce . '|' . json_encode((object)$extras, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
$expect = hash_hmac('sha256', $signStr, HMAC_SECRET);
if (!hash_equals($expect, $sig)) out(403, '签名校验失败');

// nonce 基本格式校验（16~64 位十六进制）
if (!preg_match('/^[0-9a-f]{16,64}$/i', $nonce)) out(400, 'nonce 格式错误');

// URL 白名单：只允许游戏域名，防止被当成开放代理
$host = parse_url($url, PHP_URL_HOST);
$allowed = array('zh.mxsjol.xin');
if ($host === null || !in_array($host, $allowed, true)) {
    out(403, 'URL 域名不在允许范围');
}

// ---------- 4. 路由分发 ----------
try {
    switch ($action) {
        case 'ping':
            out(0, 'ok', array('server_time' => $now));

        case 'publickey':
            // 便于前端首次获取公钥（可选，前端已内置）
            out(0, 'ok', array('pub' => RSA_PUBLIC));

        case 'identify':
            $name = identify_role($url);
            out(0, 'ok', array('name' => $name));

        case 'read':
            $bag = read_bag($url);
            out(0, 'ok', array('bag' => $bag));

        case 'grab':
            // 挂刷辅助：按攻击频率逐次抓取白名单游戏页，返回解码后的 HTML
            // URL 已做域名白名单校验；无数据库、不落盘，循环由前端驱动。
            $r = http_request($url);
            $raw = decode_page($r['body'], $r['header'], false);
            $html = strip_broadcast($raw);
            // 兜底：若剥播报误删了正文，退回未剥播报的完整解码页
            if (strpos($html, '<a') === false && strpos($raw, '<a') !== false) {
                $html = $raw;
            }
            out(0, 'ok', array('html' => $html));

        case 'gift':
            $target = isset($extras['to']) ? $extras['to'] : '';
            $item = isset($extras['item']) ? $extras['item'] : '';
            $cat = isset($extras['cat']) ? $extras['cat'] : '';
            $qty = isset($extras['qty']) ? (int)$extras['qty'] : 0;
            if ($target === '' || $item === '' || $cat === '' || $qty < 1 || $qty > 1000) {
                out(400, '赠送参数错误');
            }
            if (!in_array($cat, array('道具', '药品', '宝石'), true)) out(400, '分类错误');
            if ($cat === '宝石') out(400, '宝石类不可赠送');
            $logs = array();
            do_gift($url, $target, $item, $cat, $qty, $logs);
            out(0, '赠送成功', array('logs' => $logs));

        default:
            out(400, '未知操作');
    }
} catch (GiftResult $e) {
    out(1, $e->getMessage());
} catch (Throwable $e) {
    out(2, '处理失败：' . $e->getMessage());
}
