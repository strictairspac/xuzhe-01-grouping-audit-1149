# 澄文博运·展品护箱费用核销

基础设施 / 数据库 · 多维 SQL 分组集与账单勾稽 · 小型纯后端服务

澄文博运的 8 人展运结算组负责馆际借展和撤展。上游交付出库护箱单与承运账单，结算组核对基础箱费和保全附加费，下游财务据差异单冻结或放行结算。原先靠多张透视表，容易把未标注保全类别当作汇总、漏掉只有账单的项目，以及在逐线路和逐类别对账时重复算合计。

## 模块

1. 出库护箱清册
2. 承运账单录入
3. 线路与分类核销
4. 差异交付单

## 核心机制

PostgreSQL 用 GROUPING SETS 一次计算按馆明细、线路、类别和全批金额，用 GROUPING 位掩码区分真实空类别与汇总层。Python 核对整数分差额、单边记录及待补类，并按馆拆分差异单。

金额为人民币分，按箱计基本费，保全费按每箱每满或不足 30 分钟进位，不含税。类别未知时暂计基本费且标记待补。跨馆承运账单须各馆分摊相加对上原单才入账，未分清的账单挂起待下次确认。

## 启动

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
```

API 网关 `http://127.0.0.1:18470`。直接后端端口为 `19470`，数据库端口为 `17970`。
查看 `/health`、`/api/profile` 和 `/openapi.json`。各端口默认仅监听本地回环地址。

| 服务 | 职责 |
|---|---|
| gateway | NGINX API 反向代理 |
| backend | Python 3.11、FastAPI、Pydantic、SQLAlchemy |
| worker | SQL 持久队列、业务执行和运行证据 |
| db | PostgreSQL 16 / 输入、任务、证据和审计 |
| redis | Worker 心跳与依赖健康 |

## 演示权限

本地演示账户共用密码 `Xuzhe-lab-2026`。关闭 `SEED_DEMO` 后启动时跳过演示种子。
如需接入其他客户端，使用实际配置覆盖示例签名密钥及数据库口令。

| 账户 | 机构 | 能力 |
|---|---|---|
| `finance@demo.local` | 整批 | 查看整批差异单、各馆小计与挂起账单 |
| `nmc@demo.local` | NMC | 只看 NMC 本馆差异单与线路、类别小计 |
| `pmu@demo.local` | PMU | 只看 PMU 本馆差异单与线路、类别小计 |
| `operator@demo.local` | — | 读取并提交输入和执行任务，无差异单权限 |
| `viewer@demo.local` | — | 读取输入、任务；无差异单权限 |
| `admin@demo.local` | — | 以上权限、账户与查账权限管理、审计记录 |

管理员可用 `POST /api/users/access` 撤回某账户的查账权限，撤回后该账户对**历史**差异单的
查阅（`/api/runs/{id}/evidence`）和导出（`/api/runs/{id}/export`）同样立即返回 403。
`GET /api/users` 查看各账户当前的 `can_audit` 状态。

## 按馆差异单与分摊规则

- 护箱单每箱记录所属馆 `institution`；批次结果按馆出具差异单，线路与类别小计只在本馆内累计。
- 承运账单可拆成多条 `allocations`（馆别 + 金额，分为整数分）。只有各馆份额**相加等于**
  `billed_cents` 时才整单入账；未分摊或分摊不足/超额的单据记为挂起（`held_bills`），
  其余单据照常结算。
- 入账金额写入 `bookings` 账本，后续批次重算、重跑都以此为准；同一账单的多馆份额在同一事务内
  一次性写入，并配合按批次的咨询锁，保证并发确认时整单入账或整单留待下次。
- 整批视角（`scope: batch`）包含所有馆的差异单、整批合计和挂起账单；机构账户只拿到
  `scope: institution` 的单一差异单，看不到整批合计、其他馆数据和挂起账单明细。

## 业务交班剧本

1. 访问 `http://127.0.0.1:18470/health`，确认数据库与 worker 就绪。
2. POST `/api/auth/login` 取得操作员 JWT。随后的鉴权请求使用 `Authorization: Bearer <access_token>`。
3. GET `/api/batches` 获取交班样本 ID，再 GET `/api/batches/{id}` 读取输入和校验和。
4. POST `/api/batches` 保存这次交班快照，请求示例如下。
5. POST `/api/runs` 携带 `{"input_id":"<新批次 ID>"}` 创建后台执行。
6. GET `/api/runs/{id}` 直到状态为 `succeeded`。
7. GET `/api/runs/{id}/evidence` 查看按馆差异单（需查账权限），GET `/api/runs/{id}/export` 下载 JSON。
   管理员可以从 `/api/audit` 查到创建、排队和完成记录。

```json
{
  "label": "交班验证",
  "data": {
    "packages": [
      {
        "package_id": "BOX-GLASS-13",
        "institution": "NMC",
        "route": "EAST",
        "care": "humidity",
        "crates": 2,
        "base_cents_per_crate": 1300,
        "controlled_minutes": 31
      },
      {
        "package_id": "BOX-INK-27",
        "institution": "NMC",
        "route": "EAST",
        "care": "humidity",
        "crates": 1,
        "base_cents_per_crate": 600,
        "controlled_minutes": 30
      },
      {
        "package_id": "BOX-COIN-04",
        "institution": "NMC",
        "route": "EAST",
        "care": null,
        "crates": 1,
        "base_cents_per_crate": 900,
        "controlled_minutes": 0
      },
      {
        "package_id": "BOX-BRONZE-11",
        "institution": "PMU",
        "route": "WEST",
        "care": "shock",
        "crates": 1,
        "base_cents_per_crate": 1500,
        "controlled_minutes": 60
      }
    ],
    "invoice_lines": [
      {
        "line_id": "INV-041",
        "route": "EAST",
        "care": "humidity",
        "billed_cents": 4600,
        "allocations": [{"institution": "NMC", "cents": 4600}]
      },
      {
        "line_id": "INV-044",
        "route": "WEST",
        "care": "shock",
        "billed_cents": 2400,
        "allocations": [
          {"institution": "NMC", "cents": 1400},
          {"institution": "PMU", "cents": 1000}
        ]
      },
      {
        "line_id": "INV-045",
        "route": "SOUTH",
        "care": "dry",
        "billed_cents": 500,
        "allocations": []
      }
    ]
  }
}
```

`INV-044` 为跨馆账单，按 1400/1000 分摊后合计 2400 才整单入账；`INV-045` 未分清单，
先挂起，不影响其余单据结算。

## 目录与配置

- `backend/src/domain/` 包含业务规格、输入、样本和机制实现。
- `backend/src/routes/`、`services/`、`repositories/` 对应接口、执行和存取。
- `backend/src/models.py` 定义用户、批次、任务、运行证据与审计表。
- `backend/src/constants.py` 和 OpenAPI 定义角色与运行状态。任务状态依次为 queued、running、succeeded 或 failed。
- `.env.example` 包含回环端口、数据库驱动、Redis 地址、JWT 与 seed 配置。
- 开发时可以用 `docker compose up -d --build backend worker` 单独迭代 Python 服务。BI 或其他下游可读取导出的 JSON。
- 停止并清除本次演示数据使用 `docker compose down -v --remove-orphans`。

## 许可证

本批项目使用 MIT License，见 LICENSE。
