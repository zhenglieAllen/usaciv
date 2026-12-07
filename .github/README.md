# .github/

- `workflows/deploy.yml` —— 把 `chinaciv` 分支的 `web/` 发布到 GitHub Pages。
  发布前跑 Python 测试、JavaScript 测试与 `pipeline check` 三道闸门，闸门 FAIL 就不发布。
  `chinaciv` 分支的 `web/` 有变动时自动触发，也可以手动触发。

在线站点：<https://zhenglieallen.github.io/usaciv/>

## 两个容易踩的坑

**一、Pages 的部署分支白名单。** `github-pages` 这个环境有一份「允许哪些分支
部署」的策略，默认只有 `main` 和 `gh-pages`。工作流跑在 `chinaciv` 上，
不在名单里就会报：

> Branch "chinaciv" is not allowed to deploy to github-pages due to environment protection rules.

这个报错不挂在任何一步上，步骤全绿、job 却是 failure，日志里也看不见——
得去运行页面的注解（annotations）里翻。放行办法：

```bash
gh api -X POST repos/zhenglieAllen/usaciv/environments/github-pages/deployment-branch-policies \
  -f name=chinaciv
```

**二、推 `.github/workflows/` 下的文件需要 `workflow` 权限。** OAuth token
没有这个权限时，git 推送被拒，REST API 也建不了那个目录下的文件——而且
**API 把权限错误报成 404**，看起来像「目录不存在」，容易查错方向。SSH 密钥
不受这条限制管，所以推 git 用 SSH：

```bash
git remote set-url origin git@github.com:zhenglieAllen/usaciv.git
```
