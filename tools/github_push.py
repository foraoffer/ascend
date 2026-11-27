#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把本地仓库原样发布到 GitHub（保留完整提交历史与标签）。

为什么不直接 `git push`
------------------------
这台机器上 `github.com:443` 的 CONNECT 被代理拦掉（返回 502），
但 `api.github.com` 是通的。所以改用 GitHub 的 Git Data API：
逐个上传 blob → 组装 tree → 建 commit → 建 ref，等于用 HTTP 重放了一遍
`sender`。历史、作者、提交时间、附注标签都会原样保留。

用法
----
    # PowerShell
    $env:GITHUB_TOKEN="ghp_xxxx"
    python tools/github_push.py

    # 只想看它会做什么（不联网、不写任何东西）
    python tools/github_push.py --dry-run

    # 换个仓库名 / 私有仓库
    python tools/github_push.py --repo ascend --private

Token 权限：Fine-grained 需要 Administration:write（建仓库）+ Contents:write；
Classic 勾 repo 一项即可。用完请到 Settings → Developer settings 撤销。
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
UA = "ascend-publish/1.0"
PLACEHOLDER_MAIL = ("ascend@localhost", "localhost")


# ---------------------------------------------------------------- git 读取

def git(*args, binary=False):
    r = subprocess.run(("git",) + args, capture_output=True)
    if r.returncode != 0:
        sys.exit("git %s 失败：\n%s" % (" ".join(args), r.stderr.decode("utf-8", "replace")))
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def commit_list():
    """按时间正序返回全部提交的元信息。"""
    out = []
    for sha in git("rev-list", "--reverse", "HEAD").split():
        raw = git("show", "-s", "--format=%an%x00%ae%x00%aI%x00%cn%x00%ce%x00%cI%x00%B", sha)
        an, ae, ad, cn, ce, cd, msg = raw.split("\x00", 6)
        out.append({
            "sha": sha, "author": (an, ae, ad), "committer": (cn, ce, cd),
            "message": msg.strip("\n"), "files": tree_entries(sha),
        })
    return out


def tree_entries(sha):
    """[(mode, blob_sha, path), ...]"""
    res = []
    for line in git("ls-tree", "-r", sha).splitlines():
        if not line.strip():
            continue
        meta, path = line.split("\t", 1)
        mode, otype, osha = meta.split()
        if otype == "blob":
            res.append((mode, osha, path))
    return res


def tag_list():
    res = []
    for name in git("tag", "-l").split():
        kind = git("cat-file", "-t", name).strip()
        target = git("rev-list", "-n", "1", name).strip()
        msg = git("for-each-ref", "--format=%(contents)", "refs/tags/" + name).strip()
        tagger = None
        if kind == "tag":
            # for-each-ref 不认 %x00，用制表符分隔
            raw = git("for-each-ref", "--format=%(taggername)\t%(taggeremail)\t%(taggerdate:iso-strict)",
                      "refs/tags/" + name).strip("\n").split("\t")
            if len(raw) >= 2:
                tagger = (raw[0], raw[1].strip("<>"), raw[2] if len(raw) > 2 else "")
        res.append({"name": name, "annotated": kind == "tag", "target": target,
                    "message": msg, "tagger": tagger})
    return res


# ---------------------------------------------------------------- HTTP

class GitHubError(Exception):
    def __init__(self, code, method, path, body):
        self.code, self.method, self.path, self.body = code, method, path, body
        super().__init__("HTTP %s %s %s\n%s" % (code, method, path, body[:600]))


def call(method, path, payload=None, token=None, retries=3):
    url = path if path.startswith("http") else API + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + token)
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", UA)
    if data:
        req.add_header("Content-Type", "application/json")
    last = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=40) as resp:
                body = resp.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")
            transient = e.code in (429, 500, 502, 503, 504) or (
                e.code == 403 and "rate limit" in text.lower())
            last = GitHubError(e.code, method, path, text)
            if transient and attempt < retries - 1:
                wait = 2 * (attempt + 1)
                print("    … %s，%ss 后重试" % (e.code, wait))
                time.sleep(wait)
                continue
            raise last
        except (urllib.error.URLError, TimeoutError) as e:
            last = e
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise
    raise last  # pragma: no cover


# ---------------------------------------------------------------- 主流程

def ensure_repo(token, login, name, desc, private):
    print("→ 检查仓库 %s/%s" % (login, name))
    try:
        repo = call("GET", "/repos/%s/%s" % (login, name), token=token)
        print("  已存在：%s" % repo["html_url"])
    except GitHubError as e:
        if e.code != 404:
            raise
        print("  不存在，创建中…")
        repo = call("POST", "/user/repos", {
            "name": name,
            "description": desc,
            "private": bool(private),
            "has_issues": True,
            "has_wiki": False,
            "has_projects": False,
            "auto_init": False,
        }, token=token)
        print("  已创建：%s" % repo["html_url"])

    # 空仓库才算安全；有提交就停下来，避免覆盖
    try:
        call("GET", "/repos/%s/%s/git/refs/heads/main" % (login, name), token=token)
        sys.exit("仓库 %s/%s 已经有 main 分支了，脚本不覆盖已有内容。\n"
                 "换一个 --repo 名字，或先在网页上删掉那个仓库。" % (login, name))
    except GitHubError as e:
        if e.code == 404:
            pass  # 没有 main，可以继续
        else:
            raise
    return repo


def identity(pair, login):
    """本地占位邮箱换成 GitHub noreply，让提交能挂到你账号上。"""
    name, mail, date = pair
    if mail.endswith(PLACEHOLDER_MAIL) or "@localhost" in mail:
        mail = "%s@users.noreply.github.com" % login
    return {"name": name, "email": mail, "date": date}


def make_tree(entries, token, owner, repo, blob_cache):
    """递归组装 tree，返回远端 tree sha。"""
    root, dirs = [], {}
    for mode, osha, path in entries:
        if "/" in path:
            head, rest = path.split("/", 1)
            dirs.setdefault(head, []).append((mode, osha, rest))
        else:
            if osha not in blob_cache:
                content = git("cat-file", "blob", osha, binary=True)
                res = call("POST", "/repos/%s/%s/git/blobs" % (owner, repo), {
                    "content": base64.b64encode(content).decode("ascii"),
                    "encoding": "base64",
                }, token=token)
                blob_cache[osha] = res["sha"]
            root.append({"path": path, "mode": mode, "type": "blob", "sha": blob_cache[osha]})
    for name, sub in dirs.items():
        sha = make_tree(sub, token, owner, repo, blob_cache)
        root.append({"path": name, "mode": "040000", "type": "tree", "sha": sha})
    res = call("POST", "/repos/%s/%s/git/trees" % (owner, repo), {"tree": root}, token=token)
    return res["sha"]


def publish(token, repo_name, desc, private):
    me = call("GET", "/user", token=token)
    login = me["login"]
    print("→ 身份：%s" % login)

    repo = ensure_repo(token, login, repo_name, desc, private)
    owner, name = repo["owner"]["login"], repo["name"]

    commits = commit_list()
    tags = tag_list()
    total_blobs = len({osha for c in commits for _, osha, _ in c["files"]})
    print("→ 准备回放 %d 次提交、%d 个不同文件内容、%d 个标签"
          % (len(commits), total_blobs, len(tags)))

    blob_cache, mapping, parent = {}, {}, []
    for i, c in enumerate(commits, 1):
        tree_sha = make_tree(c["files"], token, owner, name, blob_cache)
        payload = {
            "message": c["message"],
            "tree": tree_sha,
            "parents": parent,
            "author": identity(c["author"], login),
            "committer": identity(c["committer"], login),
        }
        res = call("POST", "/repos/%s/%s/git/commits" % (owner, name), payload, token=token)
        mapping[c["sha"]] = res["sha"]
        parent = [res["sha"]]
        print("   [%d/%d] %s  %s" % (i, len(commits), res["sha"][:7],
                                     c["message"].splitlines()[0][:52]))

    call("POST", "/repos/%s/%s/git/refs" % (owner, name),
         {"ref": "refs/heads/main", "sha": parent[0]}, token=token)
    print("→ main 已指向 %s" % parent[0][:7])

    for t in tags:
        target = mapping.get(t["target"])
        if not target:
            print("   跳过标签 %s（目标不在已推送历史中）" % t["name"])
            continue
        if t["annotated"]:
            tagger = identity(t["tagger"], login) if t["tagger"] else None
            obj = call("POST", "/repos/%s/%s/git/tags" % (owner, name), {
                "tag": t["name"], "message": t["message"],
                "object": target, "type": "commit", **({"tagger": tagger} if tagger else {}),
            }, token=token)
            sha = obj["sha"]
        else:
            sha = target
        call("POST", "/repos/%s/%s/git/refs" % (owner, name),
             {"ref": "refs/tags/" + t["name"], "sha": sha}, token=token)
        print("→ 标签 %s" % t["name"])

    # 默认分支显式设为 main（新建空仓库时 GitHub 可能仍是 master）
    try:
        call("PATCH", "/repos/%s/%s" % (owner, name), {"default_branch": "main"}, token=token)
    except GitHubError as e:
        print("   （默认分支设置失败，可忽略：%s）" % e.code)

    # 校验：远端提交数应与本地一致
    remote = call("GET", "/repos/%s/%s/commits?per_page=100" % (owner, name), token=token)
    print("\n校验：本地 %d 次提交 / 远端 %d 次提交" % (len(commits), len(remote)))
    if len(remote) != len(commits):
        print("⚠ 数量不一致，请到网页确认。")
    print("\n完成 → %s" % repo["html_url"])
    print("别忘了：GitHub → Settings → Developer settings 撤销这个 token。")


def dry_run(repo_name):
    commits = commit_list()
    tags = tag_list()
    print("仓库名      : %s" % repo_name)
    print("提交        : %d" % len(commits))
    print("标签        : %s" % (", ".join(t["name"] for t in tags) or "无"))
    print("文件内容    : %d 种" % len({osha for c in commits for _, osha, _ in c["files"]}))
    print("首次提交    : %s  %s" % (commits[0]["sha"][:7], commits[0]["message"].splitlines()[0]))
    print("末次提交    : %s  %s" % (commits[-1]["sha"][:7], commits[-1]["message"].splitlines()[0]))
    print("末次文件数  : %d" % len(commits[-1]["files"]))
    print("目录        : %s" % ", ".join(sorted({p.split("/")[0] for _, _, p in commits[-1]["files"] if "/" in p})))
    print("\n（dry-run：未联网，未创建任何东西）")


def main():
    ap = argparse.ArgumentParser(description="通过 GitHub API 发布本仓库（保留历史）")
    ap.add_argument("--repo", default="ascend", help="仓库名，默认 ascend")
    ap.add_argument("--desc", default="把「系统流」从段子，变成一张会跟你算账的结算表。桌面上常驻的个人系统面板。",
                    help="仓库简介")
    ap.add_argument("--private", action="store_true", help="建成私有仓库")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不联网")
    args = ap.parse_args()

    if git("rev-parse", "--show-toplevel").strip() == "":
        sys.exit("这里不是 git 仓库")
    if args.dry_run:
        return dry_run(args.repo)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("没找到 token。先设环境变量：\n"
                 '  PowerShell:  $env:GITHUB_TOKEN="ghp_xxx"\n'
                 "  cmd:         set GITHUB_TOKEN=ghp_xxx")
    try:
        publish(token.strip(), args.repo, args.desc, args.private)
    except GitHubError as e:
        sys.exit("\n失败：%s" % e)


if __name__ == "__main__":
    main()
