# 个人待确认接口合同

辅助脚本在发送前执行本地白名单校验；服务端仍是最终合同来源。

## 顶层字段

| 字段 | 规则 |
|---|---|
| `sourceKey` | 必填，1–220 字符，稳定小写 ASCII 键 |
| `projectTitle` | 可选，1–300 字符 |
| `source` | 可选，1–64 字符 |
| `receivedAt` | 可选，Unix 毫秒或 `null` |
| `summary` | 可选，最多 20000 字符 |
| `hasAttachment` | 可选，布尔值 |
| `suggestedAction` | `新建岗位`、`更新阶段`、`关联资料`、`创建日程`、`创建待办`、`忽略`、`人工判断` 或空字符串 |
| `suggestedStage` | `已投递`、`测评`、`笔试`、`面试`、`Offer`、`拒绝`、`不适用` 或空字符串 |
| `suggestedCategory` | 技术面试、综合面试、HR面试、开放日、签约沟通、测评、笔试、宣讲会、网申截止、其他或空字符串 |
| `suggestedRound` | 第1轮、第2轮、第3轮、第4轮及以上、不适用或空字符串 |
| `suggestedTime` | 可选，Unix 毫秒或 `null` |
| `suggestedFormat` | `线上`、`线下`、`待确认` 或空字符串 |
| `relevance` / `confidence` | 可选，0–1 数值或 `null` |
| `classificationReason` | 可选，最多 2000 字符 |
| `originalUrl` | 可选，真实 `http/https` URL |
| `matchedApplicationId` | 可选，本人候选中的 UUID 或 `null` |
| `rawPayload` | 可选，只包含下列受限采集元数据 |

## rawPayload

- `localInboxId`：最多 128 字符。
- `evidenceTitles`：最多 20 项，每项最多 500 字符。
- `attachments`：最多 10 项；只允许文件名、状态、大小和 SHA-256，不允许路径或二进制。
- `recognitionStatus`、`classifierVersion`：各最多 128 字符。

服务端会用连接器所有者和 `sourceKey` 生成最终幂等键；载荷不接受 owner、tenant、用户 ID 或管理归属。
