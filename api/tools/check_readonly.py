#!/usr/bin/env python3
"""LF-1 守門：驗證 openapi.json 對外露出嘅 endpoint 全部係 read-only。

點解要呢個腳本：bibleome API 公開俾 LLM（免費、無 API key、CORS 開 "*"）。
擋濫用唔係靠 key，係靠「對外 spec 只有讀取路徑」。呢個保證好易靜靜雞破功——
有人加個 @app.post 寫 DB，忘記 include_in_schema=False，spec 就多咗條寫入路徑，
而且冇任何測試會 fail。呢個腳本就係嗰個測試。

用法：cd /var/www/bibleome.com/api && python3 tools/check_readonly.py
      exit 0 = 合格；exit 1 = 有寫入 endpoint 露咗喺 spec。

用 AST 唔用 grep：要跟埋 endpoint call 落去嘅 helper（例如 seg_feedback → db()），
淨係掃 endpoint 本身個 body 會走漏一半。

⚠️ 要掃齊**所有**掛得上 app 嘅檔，唔淨係 app.py：bml_router.py 用 @router 唔係 @app，
   第一版走漏咗佢兩個 endpoint。新增 router 檔記住加入 SOURCES。
"""
import ast
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = [os.path.join(HERE, "..", "app.py"),
           os.path.join(HERE, "..", "bml_router.py"),
           os.path.join(HERE, "..", "auth_routes.py"),
           os.path.join(HERE, "..", "user_sync_routes.py"),
           os.path.join(HERE, "..", "motif_routes.py"),
           os.path.join(HERE, "..", "answer_routes.py")]
DECOS = ("app", "router")

# INSERT IGNORE / REPLACE INTO 都要中——只寫 `INSERT\s+INTO` 會走漏 /api/bookmark。
WRITE = re.compile(
    r"\b(INSERT(?:\s+(?:IGNORE|LOW_PRIORITY|DELAYED))?\s+INTO"
    r"|UPDATE\s+\w+\s+SET|DELETE\s+FROM|REPLACE(?:\s+IGNORE)?\s+INTO"
    r"|TRUNCATE|DROP\s+TABLE|ALTER\s+TABLE)", re.I)

# 已審批嘅例外：純計數器，冇 caller 資料入 DB，係量度 LLM 採用率嘅唯一指標。
# 要加新例外，喺 code review 講清楚點解，唔好靜靜加。
ALLOWED = {("GET", "/api/passage/{pid}/ai")}


def scan(path):
    """回傳 (露出咗幾多個, [(method, path, writes) 漏咗嘅])。"""
    tree = ast.parse(open(path, encoding="utf-8").read())
    funcs = {n.name: n for n in tree.body
             if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def body_nodes(node):
        """只掃 function body，唔掃 decorator。

        ⚠️ 2183 之後 decorator 有大段英文 description=，入面嘅 "truncated"
        會被 WRITE 個 \\bTRUNCATE 中，令呢個腳本對 5 個純讀 endpoint 報假警報。
        文檔字串永遠唔會執行 SQL，掃佢冇意義又會嗌狼來了——嗌得多就冇人再理。
        """
        for stmt in node.body:
            # 裸字串 statement ＝ docstring。呢個 codebase 嘅 docstring 係廣東話
            # 工程筆記，夾雜英文（"truncated"、"delete"…），一樣會中 WRITE。
            # 佢哋唔會執行，跳過。
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) \
                    and isinstance(stmt.value.value, str):
                continue
            yield from ast.walk(stmt)

    def strings(node):
        return [n.value for n in body_nodes(node)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def callees(node):
        out = set()
        for n in body_nodes(node):
            if isinstance(n, ast.Call):
                f = n.func
                if isinstance(f, ast.Name):
                    out.add(f.id)
                elif isinstance(f, ast.Attribute):
                    out.add(f.attr)
        return out

    def writes(name, seen=None):
        seen = seen if seen is not None else set()
        if name in seen or name not in funcs:
            return []
        seen.add(name)
        fn = funcs[name]
        hits = [" ".join(w.split()[:2]).upper()
                for s in strings(fn) for w in WRITE.findall(s)]
        for c in callees(fn):
            if c in funcs and c != name:
                hits += writes(c, seen)
        return hits

    exposed, leaks = 0, []
    for name, fn in funcs.items():
        for d in fn.decorator_list:
            if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)):
                continue
            if not (isinstance(d.func.value, ast.Name) and d.func.value.id in DECOS):
                continue
            meth = d.func.attr.upper()
            if meth not in ("GET", "POST", "PUT", "DELETE", "PATCH"):
                continue
            path = d.args[0].value if d.args else "?"
            hidden = any(k.arg == "include_in_schema" and k.value.value is False
                         for k in d.keywords)
            if hidden:
                continue
            exposed += 1
            w = sorted(set(writes(name)))
            if w and (meth, path) not in ALLOWED:
                leaks.append((meth, path, w))
    return exposed, leaks


def main():
    exposed, leaks = 0, []
    for src in SOURCES:
        e, lk = scan(src)
        exposed += e
        leaks += lk

    if leaks:
        print("FAIL：以下 endpoint 會寫 DB 但露咗喺 openapi.json\n")
        for m, p, w in sorted(leaks, key=lambda r: r[1]):
            print("  %-5s %-40s %s" % (m, p, ", ".join(w)))
        print("\n修法：加 include_in_schema=False，或者證明佢應該做例外再入 ALLOWED。")
        return 1

    print("OK：spec 露出 %d 個 endpoint，全部 read-only"
          "（已審批例外 %d 個）。" % (exposed, len(ALLOWED)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
