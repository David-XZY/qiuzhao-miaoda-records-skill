# 秋招工作台 Codex 自动录入 Skill

把 JD 页面、招聘链接、截图、邮件或自然语言信息交给 Codex；当用户明确要求记录时，本 Skill 会通过已经部署的个人连接器查询本人投递候选，并把规范化结果幂等写入本人的“待确认”收件箱。用户在工作台确认后，才会形成正式投递、流程或资料。

## 安装

在 Codex 中调用 `$skill-installer`，让它从以下路径安装：

`https://github.com/David-XZY/qiuzhao-miaoda-records-skill/tree/main/skills/manage-qiuzhao-miaoda-records`

安装后可以直接发送：

> 把这个 JD 记录到我的秋招工作台：https://example.com/jobs/123

也可以只要求分析；没有明确的记录意图时，Skill 不会写入。

## 前提与边界

- 电脑上已经部署并配置 [秋招个人连接器](https://github.com/David-XZY/qiuzhao-personal-connector)。
- 所有写入都由个人连接器绑定到当前用户，Skill 不接受跨用户目标。
- 原始 Key 由连接器通过 Windows DPAPI 读取，不进入聊天、命令参数、日志或本仓库。
- Skill 不直接修改正式投递，不执行自动网申、消息发送、日历、权限或发布操作。
