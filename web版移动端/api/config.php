<?php
// ============================================================
// 密钥配置（私密）：私钥只在服务器，绝不外发
// 前端持有公钥，用于加密令牌；服务器用私钥解密
// ============================================================
define('RSA_PRIVATE', <<<'PEM'
-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQDEHI1ty/QWY2sH
JtIaV7UnJ06c8wUvqKL5LkOazWcJv6YRVYWKxn3vk+KzH9/8KQKhO1TwHYET+HlG
QFHws7Cm/OjcXBnqkb4mZDnpTErGhkTNg3Bgzw6LXJdMR0WfagchObDuScLcYxW5
pTCMg7eI6lXwWD7nw38xQwNdFEHlsz7W9dets+CGkKO3ohq4nq8T/Jrh+U8cs3EE
M9Bbsdx5VTsizRWKFiMLPcoG6d24e/EmldfOryIrJSTBuaVCtSPUmpvnA2wgTwhF
JS7zptuMbPZbtZivEL5dHCQXbXspaQFVPxuJYmaG5Kean4Ve/Q+FQDD15u+dOVam
Z8oZuNqBAgMBAAECggEADAtK3k5TQYYrtRAXODny45Ayptuttlw9OPJZE9gj/+8z
T2vv0ymNvuLFTEX3F0EcGJgi4qW5zObT6QmI8QvSZO3o+4ArHwLv+5nEDQYFHMVz
QLjDmN+cRCId1O7NocKGCSUhrrZ82Gcpu3rWn2Tipu7Ez2TonBzWWSTzGrg/2KtD
vp1KDNy5/jDi2QtgSW/RVza1FX7mdbEBFeqSv9Z7yhIbufi3VXJHK0lluBZAh31Q
XsbUCKF2pWzCSnNvAmoFx1Ez986ImUQwDrbZFiUzOunEbqbDLMY1zn9DXdEL//7T
mTxPFOX49ogVlq0iQ+opYLzDf937bsAQiiJCk/SCrwKBgQDnlUVWHRAyjm3EqmqQ
TG28/BiFRHNvlfLb/qrDkjC6bQi8hSolJikLDC3iG0W9muTm00Y6mJ74kwbRPwSH
Brhz7SRgMlqGZs8UE1QlPUeDflmWfK0u+DDSiLyp37gCgKyDlCsKZClsZA8/SD7C
mWBzAu98SFcy6XNH/VzMv66SKwKBgQDYydutjjDypx4RFuEqAu39YYb6IVQsnytV
Dhkdf3D+CARA+D5Umwy71cr0Z+ymHhmHC93xnHqQE2k4KUs2Jl5vAcEH9qqktQnW
7MyMYu3Rxqh3dtjLQdscBNNMlzAdhFo44r6Eounam0lpsNxRsNFqYddVw5QdpF9n
wsrb9IlsAwKBgEgo/hrwIWzvboq6Y0wlVIhvsSBNjP63JZ6hQwp/kgl1EiTUBabf
tihIGj/7KYcELdEzAg4eImLoRVaMIVgFoxIUUaJb7lM008+4mh6kcpUpmLbIkJoz
IdtoWglAubCl8ZtqXuL1BOdOYmXgmBXA/wm3X3JFhE5L6e0DqJfwHnBTAoGBAINI
ewh3e5z3J3Yh7OmMLKOtVBhV5qu/GHbBuuPqMXslT64op1aFLwjxR58K8H0I7Vyj
Cx0uLeriVm30U9/PDJEc9tDjyCNGn1bQwG6j2nGXZJ40EsXEc/Rb17oiNLkrVZft
eILKReRk9ehTepjeA3PxHH6Lmj75M+2aQU9Cn5YRAoGAeAMvz5dg1IR5Uulz0yNP
YL//J8/hI6IThiKEBqw1Rh+JgeVKOKZaRCvGoo5ZaaSczUn0ZpKyxJNXLo91CBkQ
HqhwvoaQSS8NeRIVYHZasFNylIzMUwvYFyDzFCY368xjupU7P7lo+Srykbi+zjxX
rGFKQWDDNMMols9WRgw5gio=
-----END PRIVATE KEY-----
PEM
);
define('RSA_PUBLIC', <<<'PEM'
-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxByNbcv0FmNrBybSGle1
JydOnPMFL6ii+S5Dms1nCb+mEVWFisZ975Pisx/f/CkCoTtU8B2BE/h5RkBR8LOw
pvzo3FwZ6pG+JmQ56UxKxoZEzYNwYM8Oi1yXTEdFn2oHITmw7knC3GMVuaUwjIO3
iOpV8Fg+58N/MUMDXRRB5bM+1vXXrbPghpCjt6IauJ6vE/ya4flPHLNxBDPQW7Hc
eVU7Is0VihYjCz3KBunduHvxJpXXzq8iKyUkwbmlQrUj1Jqb5wNsIE8IRSUu86bb
jGz2W7WYrxC+XRwkF217KWkBVT8biWJmhuSnmp+FXv0PhUAw9ebvnTlWpmfKGbja
gQIDAQAB
-----END PUBLIC KEY-----
PEM
);

// 时间戳窗口：请求时间戳与服务器时间差超过此秒数即拒绝（防重放）
define('TS_WINDOW', 60);

// 游戏服务器
define('BASE_PATH', 'http://zh.mxsjol.xin:8092/game/g.g');
define('HOST', 'http://zh.mxsjol.xin:8092');
define('UA', 'Mozilla/5.0 (SymbianOS/9.4; Series60/5.0 Nokia5800XpressMusic/51.2.007; Profile/MIDP-2.1 Configuration/CLDC-1.1) AppleWebKit/413 (KHTML, like Gecko) Safari/413');

// HMAC 完整性密钥（前端内置同一值，仅用于防篡改；保密由 RSA 承担）
define('HMAC_SECRET', 'f4a27637bbbf6c5df850e579131d01920444875913b1ea6ece1c74dc792b4553');
