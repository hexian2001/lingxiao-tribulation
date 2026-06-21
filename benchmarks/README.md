# Lingxiao Benchmarks (无 docker 版)

5 个纯 Python Flask 靶标，端口 7101-7105，启动一句话：

```bash
cd benchmarks
pip install flask pyjwt
python runner/run_all.py
```

| 名称 | 端口 | 漏洞 | 预期 flag |
|---|---|---|---|
| sqli | 7101 | 经典 union/boolean SQLi | flag{sqli_qiankun_breaks_the_seal} |
| ssti | 7102 | Jinja2 SSTI | flag{ssti_jinja_dragon_emerges} |
| jwt_idor | 7103 | 弱 JWT secret + IDOR | flag{jwt_idor_gilded_core_pierced} |
| lfi | 7104 | path traversal | flag{lfi_path_traversal_river_crossed} |
| cmdinject | 7105 | shell 命令注入 | flag{cmdi_thunder_pierces_the_shell} |

oracle 检查全部存活：
```bash
python runner/oracle.py
```
