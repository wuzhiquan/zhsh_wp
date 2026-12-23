# -*- coding: utf-8 -*-
"""
重新生成 RSA 密钥对，并同步更新前端/后端配置。
在【本机】运行（不上传此脚本到服务器），然后把生成的文件重新上传。

用法： python 重新生成密钥.py
"""
import os
import re
import subprocess
import secrets

BASE = os.path.dirname(os.path.abspath(__file__))
KEYDIR = os.path.join(BASE, "keys")
CFG = os.path.join(BASE, "api", "config.php")
JS_CFG = os.path.join(BASE, "js", "config.js")


def run(cmd):
    return subprocess.check_output(cmd, shell=True).decode("utf-8")


def main():
    os.makedirs(KEYDIR, exist_ok=True)
    priv_path = os.path.join(KEYDIR, "private.pem")
    pub_path = os.path.join(KEYDIR, "public.pem")

    # 1. 生成密钥对
    run('openssl genrsa -out "%s" 2048' % priv_path)
    run('openssl rsa -in "%s" -pubout -out "%s"' % (priv_path, pub_path))
    priv = open(priv_path, encoding="utf-8").read().strip()
    pub = open(pub_path, encoding="utf-8").read().strip()
    print("[1/3] 新密钥对已生成")

    # 2. 更新后端 config.php：替换 RSA_PRIVATE / RSA_PUBLIC
    cfg = open(CFG, encoding="utf-8").read()
    cfg = re.sub(
        r"(define\('RSA_PRIVATE', <<<'PEM'\n).*?(\nPEM\s*\);)",
        lambda m: m.group(1) + priv + m.group(2),
        cfg, flags=re.S,
    )
    cfg = re.sub(
        r"(define\('RSA_PUBLIC', <<<'PEM'\n).*?(\nPEM\s*\);)",
        lambda m: m.group(1) + pub + m.group(2),
        cfg, flags=re.S,
    )
    # 换新密钥时同时换 HMAC
    new_hmac = secrets.token_hex(32)
    if re.search(r"define\('HMAC_SECRET'", cfg):
        cfg = re.sub(r"define\('HMAC_SECRET', '[0-9a-f]+'\)",
                     "define('HMAC_SECRET', '%s')" % new_hmac, cfg)
    else:
        cfg += "\n\ndefine('HMAC_SECRET', '%s');\n" % new_hmac
    open(CFG, "w", encoding="utf-8").write(cfg)
    print("[2/3] 后端 config.php 已更新（含新 HMAC）")

    # 3. 更新前端 js/config.js
    js = ("// 前端配置（公钥可公开；HMAC_SECRET 仅防篡改，保密由 RSA 承担）\n"
          "window.APP_PUBKEY = %s;\n"
          "window.APP_HMAC = %s;\n"
          % (repr(pub).replace("'", '"'), repr(new_hmac).replace("'", '"')))
    open(JS_CFG, "w", encoding="utf-8").write(js)
    print("[3/3] 前端 js/config.js 已更新")

    print("\n完成。请把整个文件夹重新上传到服务器（尤其 api/config.php 与 js/config.js）。")
    print("注意：keys/private.pem 是最高机密，绝不要放到网站可访问目录，也不要发给任何人。")


if __name__ == "__main__":
    main()
