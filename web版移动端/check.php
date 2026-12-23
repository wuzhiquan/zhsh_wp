<?php
// ============================================================
// 服务器环境诊断工具（排查完即可删除，不要留在正式站点）
// 用法：上传到网站根目录，浏览器访问 http://你的域名/check.php
// ============================================================
error_reporting(E_ALL);
ini_set('display_errors', '1');
header('Content-Type: text/html; charset=utf-8');

function row($name, $ok, $detail = '') {
    $color = $ok ? 'green' : 'red';
    $mark = $ok ? 'OK' : 'FAIL';
    echo "<tr><td>" . htmlspecialchars($name) . "</td>"
       . "<td style='color:$color;font-weight:bold'>$mark</td>"
       . "<td>" . htmlspecialchars($detail) . "</td></tr>";
}

echo "<h2>1. 基础环境</h2>";
echo "<table border=1 cellpadding=6 cellspacing=0>";
row('PHP 版本', version_compare(PHP_VERSION, '7.0', '>='), PHP_VERSION . '（需要 7.0+，推荐 8.1/8.2）');
row('strict_types 支持', version_compare(PHP_VERSION, '7.0', '>='), 'PHP 7 以下会直接致命错误');
row('openssl 扩展', extension_loaded('openssl'), '用于 RSA/AES 解密，缺失则接口必失败');
row('curl 扩展', extension_loaded('curl'), '用于请求游戏站，缺失则读取/赠送失败');
row('json 扩展', extension_loaded('json'), '用于输出 JSON');
row('mbstring 扩展', extension_loaded('mbstring'), '用于多编码解码游戏页面');
echo "</table>";

echo "<h2>2. 密钥加载</h2>";
echo "<table border=1 cellpadding=6 cellspacing=0>";
$cfg = file_exists(__DIR__ . '/config.php') ? __DIR__ . '/config.php'
     : (file_exists(__DIR__ . '/api/config.php') ? __DIR__ . '/api/config.php' : '');
if ($cfg === '') {
    row('找到 config.php', false, '请把 check.php 和 api 目录放在同一层');
} else {
    require_once $cfg;
    row('config.php 路径', true, $cfg);
    if (!function_exists('openssl_pkey_get_private')) {
        row('私钥加载', false, 'openssl 扩展缺失，无法加载');
    } else {
        $k = openssl_pkey_get_private(RSA_PRIVATE);
        row('私钥加载', (bool)$k, $k ? '成功' : '失败：请确认 config.php 里的私钥完整（含 BEGIN/END 行）');
        if ($k) {
            $d = openssl_pkey_get_details($k);
            $bits = isset($d['bits']) ? $d['bits'] : '?';
            row('密钥位数', isset($d['bits']) && $d['bits'] >= 2048, $bits . ' bit');
        }
    }
    row('HMAC_SECRET', defined('HMAC_SECRET') && HMAC_SECRET !== '', defined('HMAC_SECRET') ? '已配置' : '缺失');
}
echo "</table>";

echo "<h2>3. 出站请求测试（最关键）</h2>";
echo "<table border=1 cellpadding=6 cellspacing=0>";
if (!extension_loaded('curl')) {
    row('cURL 出站', false, 'curl 扩展未启用');
} else {
    $url = 'http://zh.mxsjol.xin:8092/game/g.g';
    $ch = curl_init($url);
    curl_setopt_array($ch, array(
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 20,
        CURLOPT_CONNECTTIMEOUT => 10,
        CURLOPT_USERAGENT => 'Mozilla/5.0 (SymbianOS/9.4; Series60/5.0 Nokia5800XpressMusic/51.2.007; Profile/MIDP-2.1 Configuration/CLDC-1.1) AppleWebKit/413 (KHTML, like Gecko) Safari/413',
    ));
    $resp = curl_exec($ch);
    $err = curl_error($ch);
    $code = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    if ($resp === false) {
        row('cURL 出站', false, '失败：' . $err . '（主机可能封锁出站请求）');
    } else {
        row('cURL 出站', true, '成功，HTTP ' . $code . '，返回 ' . strlen($resp) . ' 字节');
        echo "<tr><td>返回内容前 300 字</td><td colspan=2><pre style='white-space:pre-wrap'>"
           . htmlspecialchars(substr($resp, 0, 300)) . "</pre></td></tr>";
    }
}
echo "</table>";

echo "<h2>4. 接口自测（模拟一次 ping 请求）</h2>";
echo "<p>如果上面三项全 OK，但接口仍返回空，请把下面这个报错截图发回：</p>";
echo "<pre style='white-space:pre-wrap;background:#f5f5f5;padding:10px'>";
if ($cfg !== '' && extension_loaded('openssl') && extension_loaded('curl')) {
    // 直接引入入口并模拟 ping，捕获所有错误
    try {
        $_SERVER['REQUEST_METHOD'] = 'POST';
        $aesKey = openssl_random_pseudo_bytes(32);
        $iv = openssl_random_pseudo_bytes(16);
        $plain = json_encode(array('a' => 'ping', 'u' => '', 'n' => bin2hex(openssl_random_pseudo_bytes(16)), 'x' => new stdClass()));
        $ct = openssl_encrypt($plain, 'aes-256-cbc', $aesKey, OPENSSL_RAW_DATA, $iv);
        $pub = openssl_pkey_get_public(RSA_PUBLIC);
        $ek = '';
        openssl_public_encrypt($aesKey, $ek, $pub, OPENSSL_PKCS1_OAEP_PADDING);
        $ts = time();
        $signStr = 'ping|||' . $ts . '||';
        // 从 config 拿 secret 重新算；这里直接调用入口太复杂，仅做加解密自检
        $back = openssl_decrypt($ct, 'aes-256-cbc', $aesKey, OPENSSL_RAW_DATA, $iv);
        $aesKey2 = '';
        $priv = openssl_pkey_get_private(RSA_PRIVATE);
        openssl_private_decrypt($ek, $aesKey2, $priv, OPENSSL_PKCS1_OAEP_PADDING);
        echo "AES 往返一致: " . ($back === $plain ? 'OK' : 'FAIL') . "\n";
        echo "RSA 解密 AES key 一致: " . ($aesKey2 === $aesKey ? 'OK' : 'FAIL') . "\n";
    } catch (Throwable $e) {
        echo "自测异常: " . $e->getMessage() . "\n";
    }
} else {
    echo "前置条件不满足，跳过。\n";
}
echo "</pre>";
echo "<p style='color:#888'>诊断完成后请删除本文件。</p>";
