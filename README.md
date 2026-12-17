# 宠物寄养管理系统

《Django Web 应用开发》开放式任务书 · 主题 4「宠物寄养管理」的完整实现。
系统分两套入口：**店员后台**（档案管理、开单、状态流转、统计看板）与 **客户自助中心**（注册、宠物档案、自助预约、自助取消），
覆盖「建档 → 预约 → 入住 → 离店 → 结算 → 统计」全流程，并把房间容量、取消退款、预约总量做成可配置的业务规则。

- 仓库：<https://github.com/xxy-1220/petcare-boarding-system>
- 后端自检：**108 项检查**（后台 57 项 + 客户中心 51 项，`scripts/smoke_test.py` 与 `scripts/portal_test.py`）
- 技术栈：Python 3.12 + Django 5.2 LTS + MySQL 8.0 + 原生 Ajax（fetch）+ Bootstrap 5.3.3 + ECharts 5.5.1
- 前端资源全部本地化（`petcare/static/vendor`），不依赖 CDN，断网也能正常演示

---

## 目录

- [功能特性](#功能特性)
- [技术栈](#技术栈)
- [系统架构](#系统架构)
- [目录结构](#目录结构)
- [快速开始](#快速开始)
- [演示账号与数据](#演示账号与数据)
- [环境变量](#环境变量)
- [数据库与数据模型](#数据库与数据模型)
- [页面与接口一览](#页面与接口一览)
- [统一约定](#统一约定)
- [状态机与业务规则](#状态机与业务规则)
- [管理命令](#管理命令)
- [自检与测试](#自检与测试)
- [任务书要求对照](#任务书要求对照)
- [常见问题](#常见问题)
- [已知限制](#已知限制)

---

## 功能特性

### 店员后台（`/login/` 登录后）

| 模块 | 能力 |
| --- | --- |
| 登录 | 账号 + 密码 + 图片验证码；密码 `create_user` 哈希存储；Session 登录态；失败按「验证码错 / 账号密码错 / 账号禁用」分级提示 |
| 首页看板 | 8 项实时指标（主人、宠物、房间、累计单量、今日新开、在住、待入住、客户待确认）、最近 6 条预约、最近 3 条未读提醒 |
| 主人档案 | 弹窗增删改、姓名/手机号模糊搜索、分页、名下宠物数；手机号唯一且校验 11 位格式 |
| 宠物档案 | 弹窗增删改、照片上传与即时预览、生日日期控件、体重两位小数；按宠物名/主人名/手机号/品种搜索 |
| 房间管理 | 房型（猫舍 / 小型犬房 / 大型犬房 / 隔离房）、容量、备注；**按指定日期**查看占用；房间数与全店床位双上限 |
| 服务项目 | 按天（寄养）或按次（洗护、接送）计价，单价与服务时长 |
| 寄养预约 | 开单/编辑、关键字 + 状态 + 来源组合筛选、状态一键流转（入住 / 完成 / 取消 / 未到店）、取消时自动结算退款与扣款 |
| 统计分析 | 4 个真实数据库聚合接口：近 6 个月预约趋势（折线）、物种分布（饼）、服务使用排行（柱）、状态占比（环形玫瑰） |
| 消息提醒 | 客户预约 / 取消自动生成站内提醒；侧边栏未读角标、单条已读并跳转、全部已读；Django 后台也能批量标记 |
| 住址导出 | openpyxl 一键导出 xlsx：全部客户 / 只导用过「宠物接送」的客户 / 只导缺住址的客户 |
| 客户查询 | 免登录的 `/query/` 页面：手机号 + 宠物名双要素只读查询，手机号脱敏展示 |

### 客户自助中心（`/portal/`）

| 页面 | 能做什么 |
| --- | --- |
| 注册 `/portal/register/` | 手机号没登记过 → 新建主人档案并开号；手机号已有档案（老客户）→ 需填一只该手机号名下宠物名做归属验证；一个手机号只能注册一个账号 |
| 登录 `/portal/login/` | 账号 + 密码 + 验证码；店员账号误入会提示正确入口 |
| 我的主页 `/portal/` | 宠物数、预约数、待入住、在住、累计消费 5 项统计；房位余量可按「今天 / 明天 / 三天后 / 一周后 / 自选日期」切换；最近 5 条预约 |
| 我的宠物 `/portal/pets/` | 自助新增 / 编辑 / 删除宠物，支持照片；同一主人下禁止同名；已有预约引用的宠物不允许删除 |
| 新建预约 `/portal/booking/` | 选宠物、选服务、填入住离店日期；按物种与体重**自动分配房间**，实时显示预估金额与所选日期各房型余位；未完成预约达上限时直接拦截 |
| 我的预约 `/portal/bookings/` | 状态、天数、金额、房间；待入住/在住记录显示免费取消截止时间，超时标红，取消前二次确认，取消后提示退款结果 |
| 我的资料 `/portal/profile/` | 修改姓名与住址（手机号是档案归属凭据，只能门店改） |

### 平台能力

- **双角色隔离**：`LoginRequiredMiddleware` 统一拦截未登录请求（路径白名单放行），`RoleGuardMiddleware` 让店员区与客户区互不串门。
- **床位按日期占用**：房间占用口径是「入住日 ≤ 当天 < 离店日」，不同月份互不重叠的预约不会被叠加成「4/2 假满」。
- **预约三重校验**：离店必须晚于入住、同一宠物时段不重叠、房间在该时段不超容量（模型层 `Booking.clean()`，客户预约链路显式 `full_clean()`）。
- **天数与金额自动计算**：`Booking.save()` 按日期差与计费单位算出 `days`、`amount` 并落库，前端无法手改。
- **取消与退款政策**：免费取消截止时间 = 入住日 0 点往前推 `FREE_CANCEL_HOURS`（默认 24 小时）；窗口内取消全额退，超时取消不退，到期未到标记「未到店」同样不退。
- **三道上限**：房间数上限、全店总床位上限、未完成预约总量上限，全部可在 `.env` 调整，超限由接口直接拦下。
- **统一 JSON 结构**：成功 `{status:true, data, error:null}`，失败 `{status:false, data:null, error:{字段:[消息]}}`，失败也返回 HTTP 200，前端把错误精确渲染到对应输入框。

---

## 技术栈

| 层 | 选型 |
| --- | --- |
| 语言 / 框架 | Python 3.12 + Django 5.2 LTS |
| 数据库 | MySQL 8.0（`utf8mb4` + `STRICT_TRANS_TABLES`）；可切换 SQLite 做无 MySQL 环境的临时自测 |
| 数据库驱动 | PyMySQL 1.2（`petcare/__init__.py` 中 `install_as_MySQLdb()` 伪装成 MySQLdb） |
| 前端 | 原生 HTML 模板继承 + Bootstrap 5.3.3 + 原生 `fetch` Ajax + ECharts 5.5.1（全部本地文件） |
| Excel | openpyxl 3.1（批量导入、导入模板、住址导出） |
| 图片 | Pillow 13（验证码绘制、宠物照片上传） |
| 认证 | Django `auth` + Session；`authenticate` 校验哈希密码；自定义认证/角色中间件 |
| 测试 | `django.test.Client` 内存请求 + 自定义断言脚本（57 + 51 项） |

> Django 5.2 而不是 6.x：Django 6.x 要求 MySQL ≥ 8.4，课程环境普遍是 MySQL 8.0，用 5.2 LTS 才能直接连上。

---

## 系统架构

```
浏览器（店员后台 /login/  ·  客户中心 /portal/  ·  免登录查询 /query/）
        │  HTML + fetch(/api/...)
        ▼
Django（MIDDLEWARE：Session → CSRF → Authentication → 登录拦截 → 角色隔离）
        │
        ├─ core/      公共层：统一 JSON、分页、验证码、站内提醒、中间件、登录页/看板
        ├─ archive/   档案层：Owner / Pet / Room / ServiceType + Excel 导入导出
        ├─ booking/   业务层：Booking 状态机、占用计算、取消政策、容量闸门
        ├─ stats/     统计层：4 个只读聚合接口（ECharts 数据源）
        ├─ portal/    客户层：注册登录、宠物、资料、自助预约、自助取消
        │
        ▼
MySQL 8.0（库 petsitter，utf8mb4）          上传文件 → petcare/media/pets/
```

请求约定：

- 页面路由与业务接口分离：页面返回模板空壳，数据由前端 `fetch` 调 `/api/` 下的接口再渲染。
- 所有接口统一走 `core.responses.ok/fail/form_errors`，不在视图里直接 `JsonResponse`。
- 前端请求与交互封装集中在 `petcare/static/js/app.js`（`PetCare` 命名空间）。

---

## 目录结构

```
宠物寄养/
├── README.md                     本文件
├── .env.example                  环境变量模板（复制到 petcare/.env）
├── .gitignore
├── 启动.bat                      一键启动（使用项目根的 .venv）
├── 宠物批量导入.xlsx              宠物导入模板（页面可一键打开/重新生成）
├── .venv/                        虚拟环境（不入库）
└── petcare/                      Django 项目目录（manage.py 所在）
    ├── manage.py
    ├── requirements.txt
    ├── .env                      本地配置：数据库密码、门店上限（不入库）
    ├── petcare/
    │   ├── settings.py           数据库、中间件、模板、静态文件、白名单、业务上限
    │   ├── urls.py               根路由（页面 + /api/ + /portal/ + media 映射）
    │   └── __init__.py           pymysql 伪装 MySQLdb
    ├── core/                     公共层
    │   ├── middleware.py         LoginRequiredMiddleware / RoleGuardMiddleware
    │   ├── captcha.py            Pillow 动态验证码图片
    │   ├── responses.py          统一 JSON（ok / fail / form_errors）
    │   ├── pagination.py         自定义分页（页码过多显示省略号）
    │   ├── models.py             StaffNotice（店员站内提醒）
    │   ├── notices.py            客户预约 / 取消 → 生成提醒
    │   ├── context_processors.py 全局注入待确认数、未读提醒数、预约容量
    │   ├── views.py              登录/登出/验证码/看板/提醒中心/公开查询
    │   └── urls.py               店员侧页面路由总表
    ├── archive/                  档案层
    │   ├── models.py             Owner / Pet / Room / ServiceType
    │   ├── forms.py              4 个 ModelForm
    │   ├── importers.py          Excel 解析、按「手机号 + 宠物名」判重、逐行报错
    │   ├── views.py              列表 / 保存 / 删除 / 导入 / 模板 / 住址导出
    │   └── management/commands/seed_demo.py   演示数据初始化
    ├── booking/                  业务层
    │   ├── models.py             Booking（状态机、自动算天数金额、三重校验、取消结算字段）
    │   ├── policies.py           cancel_preview / apply_cancel / apply_no_show
    │   ├── capacity.py           未完成预约总量闸门
    │   ├── views.py              列表 / 开单 / 状态流转 / 删除
    │   └── management/commands/mark_no_show.py  批量标记未到店
    ├── stats/                    统计层：monthly / species / services / status
    ├── portal/                   客户中心
    │   ├── forms.py              注册、登录、资料、宠物、预约五套表单
    │   ├── services.py           pick_room 自动分房 / estimate_amount 估价 / availability_for 余位
    │   ├── views.py              7 个页面 + 取消预约 + 余位接口
    │   └── urls.py
    ├── templates/                19 个模板：base / 店员 8 页 / 客户 8 页 / 查询页等
    ├── static/
    │   ├── css/app.css, portal.css
    │   ├── js/app.js             fetch 封装、toast、分页组件、字段级错误渲染
    │   └── vendor/               bootstrap 5.3.3、echarts 5.5.1（本地文件）
    ├── scripts/
    │   ├── create_db.py          按 .env 建库（utf8mb4）
    │   ├── inspect_db.py         打印库中各表行数（证明数据真实落库）
    │   ├── smoke_test.py         后台 57 项自检
    │   └── portal_test.py        客户中心 51 项自检
    └── media/                   宠物照片上传目录（不入库）
```

---

## 快速开始

### 前置条件

- Python 3.12（Django 5.2 需要 3.10+）
- MySQL 8.0（可选：没有 MySQL 时可用 SQLite 临时跑通）

### 1. 克隆项目

```powershell
git clone https://github.com/xxy-1220/petcare-boarding-system.git
cd petcare-boarding-system
```

### 2. 建虚拟环境并安装依赖

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\petcare\requirements.txt
```

> 启动脚本 `启动.bat` 会直接用项目根的 `.venv\Scripts\python.exe`，所以虚拟环境必须建在项目根。

### 3. 准备数据库

```sql
CREATE DATABASE petsitter DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
```

也可以让脚本自动建库（读 `petcare/.env` 里的配置）：

```powershell
cd petcare
..\.venv\Scripts\python.exe scripts\create_db.py
```

### 4. 配置环境变量

```powershell
cd petcare
Copy-Item ..\.env.example .env
# 编辑 .env，把 PET_DB_PASSWORD 改成本机 MySQL 密码
```

### 5. 建表 + 灌演示数据

```powershell
cd petcare
..\.venv\Scripts\python.exe manage.py migrate
..\.venv\Scripts\python.exe manage.py seed_demo
```

`seed_demo` 全程使用 `get_or_create`，**可重复执行**，已存在的数据不会重复插入。

### 6. 启动

```powershell
# 方式一：双击项目根的 启动.bat
# 方式二：命令行
cd petcare
..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

浏览器打开：

| 入口 | 地址 | 说明 |
| --- | --- | --- |
| 店员后台 | <http://127.0.0.1:8000/login/> | 账号 `staff` / 密码 `petcare123` |
| 客户中心 | <http://127.0.0.1:8000/portal/login/> | 演示账号 `wangfang` / `liwenbo`，密码 `petcare123` |
| 客户自助查询 | <http://127.0.0.1:8000/query/> | 无需登录，手机号 + 宠物名 |
| Django 后台 | <http://127.0.0.1:8000/admin/> | 需 `createsuperuser` 建超级管理员 |

### 无 MySQL 的临时方案

在 `petcare/.env` 里改成：

```
PET_DB_ENGINE=sqlite
```

然后重新 `migrate` + `seed_demo`，数据写入 `petcare/db.sqlite3`，其余功能不受影响。

---

## 演示账号与数据

`python manage.py seed_demo` 会创建：

| 类型 | 账号 / 数据 | 密码 | 说明 |
| --- | --- | --- | --- |
| 店员 | `staff` | `petcare123` | `is_staff=True`，可进 Django 后台登录页；要管理后台模型需另建超级管理员 |
| 客户 | `wangfang`（王芳） | `petcare123` | 已绑定主人档案，可直接演示客户中心 |
| 客户 | `liwenbo`（李文博） | `petcare123` | 同上，可与 wangfang 并行演示 |

演示数据规模：

- **主人 4 位**：王芳、李文博、赵敏、孙悦（手机号 `13800000001` ~ `13800000004`）；后两位刻意没开账号，用于演示「老客户凭宠物名绑定档案」的注册流程
- **宠物 8 只**：团子、煤球、可乐、布丁、大黄、年糕、咪咪、豆豆（猫 4 / 狗 4，含品种、体重、备注）
- **房间 6 间 / 12 个床位**：CAT-01(2)、CAT-02(2)、DOG-S1(3)、DOG-S2(2)、DOG-B1(2)、ISO-01(1)
- **服务项目 5 个**：标准寄养 80/天、豪华单间寄养 150/天、基础洗护 60/次、精细美容 120/次、宠物接送 40/次
- **历史预约 18 条**：摊到最近 6 个月，覆盖待入住 / 在住 / 已完成 / 已取消，保证统计图有分布
- **客户自助预约 1 条**：`wangfang` 名下、状态「待入住」、经办人是客户账号，配套生成 1 条未读站内提醒，登录即可看到侧边栏角标

客户查询页可直接试：手机号 `13800000001` + 宠物名 `团子`。

---

## 环境变量

配置文件为 `petcare/.env`（不提交到仓库，模板见 `.env.example`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `PET_DB_ENGINE` | `mysql` | `mysql` 走 MySQL；`sqlite` 走 `petcare/db.sqlite3` |
| `PET_DB_NAME` | `petsitter` | 数据库名 |
| `PET_DB_USER` | `root` | 数据库账号 |
| `PET_DB_PASSWORD` | 空 | 数据库密码，**只放在 .env，不进代码** |
| `PET_DB_HOST` | `127.0.0.1` | 数据库地址 |
| `PET_DB_PORT` | `3306` | 数据库端口 |
| `PET_MAX_ROOMS` | `8` | 房间数量上限（新增房间时校验） |
| `PET_MAX_CAPACITY` | `15` | 全店总床位上限（新增/修改房间时校验） |
| `PET_MAX_BOOKINGS` | `24` | 未完成预约（待入住 + 在住）总量上限 |
| `PET_FREE_CANCEL_HOURS` | `24` | 免费取消窗口：入住日 0 点往前推的小时数 |

改完 `.env` 需重启 `runserver` 生效（`settings.py` 在启动时读取一次）。

---

## 数据库与数据模型

### 迁移

| 应用 | 迁移 |
| --- | --- |
| `archive` | `0001_initial` → `0002_alter_pet_species` → `0003_owner_user` → `0004_alter_owner_user` |
| `booking` | `0001_initial` → `0002_booking_cancel_fee_booking_cancel_type_and_more` |
| `core` | `0001_initial`（店员提醒表） |
| `stats` | 无模型，不建表 |

```powershell
cd petcare
..\.venv\Scripts\python.exe manage.py makemigrations
..\.venv\Scripts\python.exe manage.py migrate
```

### 业务表

| 表 | 用途 |
| --- | --- |
| `archive_owner` | 主人档案：姓名、手机号（唯一）、住址、绑定账号（一对一，`SET_NULL`） |
| `archive_pet` | 宠物档案：物种（猫/狗）、品种、生日、体重、照片、备注；`(owner, name)` 唯一 |
| `archive_room` | 房间：编号（唯一）、房型、容量、备注 |
| `archive_servicetype` | 服务项目：单价、计价单位（每天/每次）、服务时长 |
| `booking_booking` | 寄养预约：宠物/房间/服务外键、入住离店、天数、金额、状态、经办人、退款与扣款结算字段 |
| `core_staffnotice` | 店员站内提醒：类型、标题、详情、跳转链接、已读标记 |
| `auth_user` 等 | Django 内置用户、会话、权限表 |

关系与外键策略：

- `Owner.user` 一对一 `auth_user`，`on_delete=SET_NULL` —— 账号注销后档案与历史预约不断链。
- `Pet.owner` 级联删除（宠物依附主人）；`(owner, name)` 唯一约束防止同主人下重名宠物。
- `Booking.pet / room / service` 全部 `PROTECT` —— 被预约引用的档案不能随手删，接口会返回友好提示。
- `Booking.created_by` 记录经办人：店员开单记店员账号，客户自助预约记客户账号；「客户自助单」的判定就是 `created_by` 绑定了主人档案。

金额统一 `DECIMAL(10, 2)`，天数在保存时按日期差算出（最少 1 天）。

---

## 页面与接口一览

### 页面路由

| 路径 | 说明 |
| --- | --- |
| `/login/`、`/logout/`、`/captcha/` | 店员登录、登出、验证码图片（PNG） |
| `/` | 店员首页看板 |
| `/owners/`、`/pets/`、`/rooms/`、`/services/` | 四个档案管理页（数据走 Ajax） |
| `/bookings/` | 寄养预约管理页（支持 `?status=pending&source=customer`） |
| `/stats/` | 统计分析页（4 张 ECharts 图） |
| `/notices/`、`/notices/read-all/`、`/notices/<pk>/read/` | 消息提醒列表、全部已读、单条已读（可跳转业务页） |
| `/query/` | 免登录客户自助查询页（白名单放行） |
| `/portal/login/`、`/portal/register/`、`/portal/logout/` | 客户注册 / 登录 / 登出 |
| `/portal/`、`/portal/pets/`、`/portal/profile/` | 客户主页、我的宠物、我的资料 |
| `/portal/booking/`、`/portal/bookings/` | 新建预约、我的预约 |
| `/portal/bookings/<pk>/cancel/` | 客户自助取消（POST，按政策结算） |
| `/admin/` | Django 自带后台（主人、宠物、房间、服务、预约、店员提醒已注册） |

### 业务接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/owners/?q=&page=` | 主人列表（姓名/手机号模糊搜索 + 分页） |
| GET | `/api/owners/options/` | 主人下拉选项 |
| POST | `/api/owners/save/`、`/api/owners/<pk>/save/` | 新增 / 修改主人 |
| POST | `/api/owners/<pk>/delete/` | 删除主人（名下宠物被引用时拒绝） |
| GET | `/api/owners/address-export/?scope=all\|pickup\|missing` | 导出客户住址一览 xlsx |
| GET | `/api/pets/?q=&page=` | 宠物列表（宠物名/主人名/手机号/品种搜索） |
| POST | `/api/pets/save/`、`/api/pets/<pk>/save/` | 新增 / 修改宠物（含照片 `multipart`） |
| POST | `/api/pets/<pk>/delete/` | 删除宠物（被预约引用时拒绝） |
| POST | `/api/pets/import/` | Excel 批量导入宠物档案 |
| POST | `/api/pets/template-open/` | 用 Excel/WPS 打开项目目录里的导入模板 |
| GET | `/api/rooms/?q=&d=YYYY-MM-DD&page=` | 房间列表 + 指定日期的占用与门店上限 |
| POST | `/api/rooms/save/`、`/api/rooms/<pk>/save/` | 新增 / 修改房间（房间数与床位双上限） |
| POST | `/api/rooms/<pk>/delete/` | 删除房间（被预约引用时拒绝） |
| GET | `/api/services/?q=&page=` | 服务项目列表 |
| POST | `/api/services/save/`、`/api/services/<pk>/save/` | 新增 / 修改服务项目 |
| POST | `/api/services/<pk>/delete/` | 删除服务项目（被预约引用时拒绝） |
| GET | `/api/bookings/?q=&status=&source=&page=` | 预约列表（关键字 + 状态 + 来源） |
| GET | `/api/bookings/options/` | 开单弹窗下拉数据（宠物/房间/服务/状态） |
| POST | `/api/bookings/save/`、`/api/bookings/<pk>/save/` | 新建 / 编辑预约（新建先过总量闸门） |
| POST | `/api/bookings/<pk>/status/` | 状态流转（取消 / 未到店自动结算退款与扣款） |
| POST | `/api/bookings/<pk>/delete/` | 物理删除（清理录错的单） |
| GET | `/api/stats/monthly/` | 近 6 个月预约数（缺失月份补 0） |
| GET | `/api/stats/species/` | 宠物物种分布 |
| GET | `/api/stats/services/` | 服务使用排行 |
| GET | `/api/stats/status/` | 预约状态占比 |
| POST | `/api/public/query/` | 免登录查询：手机号 + 宠物名 → 宠物档案与全部预约记录（手机号脱敏） |
| GET | `/portal/api/availability/?check_in=&check_out=` | 客户侧实时房位余量（三类房型，隔离房不计） |

---

## 统一约定

### 响应体

```json
{
  "status": true,
  "data": { "items": [], "page": {} },
  "error": null
}
```

```json
{
  "status": false,
  "data": null,
  "error": { "phone": ["请输入有效的 11 位手机号"] }
}
```

- 前端只认 `status` 判断成败，因此**失败也返回 HTTP 200**，错误结构固定。
- `error` 的 key 是字段名时，前端把错误挂到对应输入框下方；`__all__` 表示表单顶部横幅。
- `form_errors(form)` 把 Django 表单错误统一转成该结构。

### 分页

- 全站每页 8 条（`core/pagination.py` 的 `PAGE_SIZE`）。
- 元信息：`number`、`total_pages`、`total`、`has_previous`、`has_next`、`page_range`、`page_size`。
- `page_range` 在页码过多时插入 `null` 占位，前端渲染成省略号（如 `1 … 5 6 7 … 20`）。
- `?page=999` 这类越界值兜底到最后一页，不抛 `EmptyPage`。

### 安全与隔离

- 密码统一走 `create_user` / `set_password` 哈希，任何地方不落明文。
- 验证码存 Session 且 `pop` 一次性消费，图片响应带 `no-store`。
- 客户侧查询一律带 `owner=request.owner` 条件，拿别人的 id 直接 404。
- 客户预约表单的宠物下拉在 `__init__` 里限定为本人宠物，伪造 id 会在校验阶段被拒。

---

## 状态机与业务规则

### 预约状态（`booking.status`）

| 状态 | 含义 | 出口 |
| --- | --- | --- |
| `pending` | 待入住（含客户自助提交、待门店确认） | 入住 → `staying`；取消 → `cancelled`；到期未到 → `no_show` |
| `staying` | 在住 | 离店 → `done`；取消 → `cancelled`（按政策结算） |
| `done` | 已完成 | 终态 |
| `cancelled` | 已取消（记录退款额、扣款额、取消类型、取消时间） | 终态 |
| `no_show` | 未到店（不退款，扣款 = 订单金额） | 终态 |

`CLOSED_STATUS = (done, cancelled, no_show)` 是全站唯一的「不占床位」口径，房间占用、房位余量、预约总量都引用它。

### 房间占用与自动分房

- 某一天的占用 = 该房间「入住日 ≤ 当天 < 离店日」且未关闭的预约数。
- 客户预约自动分房（`portal/services.py: pick_room`）：
  - 猫 → 只找猫舍；
  - 狗：体重 ≥ 15kg 优先大型犬房、< 15kg 优先小型犬房，首选房型满了再退而求其次；
  - 一间房在该时段已占数 < 容量才算有空位。
- 余位（`availability_for`）：对每间房取 `max(容量 − 该时段占用, 0)` 后按房型累加；**隔离房不对外计入余位**。

### 取消与退款

| 时间点 | 取消类型 | 退款 | 扣款 |
| --- | --- | --- | --- |
| 免费取消截止前（入住日 0 点 − `FREE_CANCEL_HOURS`） | `free` | 订单金额 | 0 |
| 截止后，含在住期间退订 | `late` | 0 | 订单金额 |
| 入住日已过仍「待入住」，店员点「未到店」或跑 `mark_no_show` | `no_show` | 0 | 订单金额 |

客户端「我的预约」显示每条待入住/在住记录的免费取消截止时间，超时标红提示「已超时，取消不退款」，取消需二次确认。

### 三道上限

| 规则 | 校验位置 | 配置项 |
| --- | --- | --- |
| 房间数量上限 | `room_save`（新增时） | `PET_MAX_ROOMS` |
| 全店总床位上限 | `room_save`（新增/修改时，排除自身） | `PET_MAX_CAPACITY` |
| 未完成预约总量上限 | `booking_save`（新建）与客户预约页 | `PET_MAX_BOOKINGS` |

预约总量统计口径：排除 `done / cancelled / no_show`，且只算离店日未过的单，历史遗留单不会永久吃掉额度。

### Excel 批量导入规则

- 固定表头：`主人姓名 | 手机号 | 宠物名 | 物种 | 品种 | 体重 | 备注`，只校验前两列，允许自行加列。
- 按手机号 `get_or_create` 主人；同一主人下同名宠物自动跳过（不算失败）。
- 单行错误只跳过该行，返回 `{created, skipped, failed:[{row, message}], total}`，页面按行号提示。
- 支持 `猫/狗` 与 `cat/dog`，`犬` 视作狗；模板内置物种下拉、11 位手机号、体重数字三类数据验证。

---

## 管理命令

| 命令 | 说明 |
| --- | --- |
| `python manage.py migrate` | 建表 / 升级表结构 |
| `python manage.py seed_demo` | 灌演示数据（店员账号、主人、宠物、房间、服务、预约、客户账号、待确认单与提醒），幂等 |
| `python manage.py mark_no_show` | 把入住日已过、仍「待入住」的单批量标记为未到店（不退款） |
| `python manage.py mark_no_show --dry-run` | 只列出会处理哪些单，不改库 |
| `python manage.py createsuperuser` | 新建超级管理员（管理 Django 后台模型数据） |
| `python manage.py runserver 127.0.0.1:8001` | 换端口启动 |

---

## 自检与测试

```powershell
cd petcare
..\.venv\Scripts\python.exe scripts\smoke_test.py    # 后台 57 项
..\.venv\Scripts\python.exe scripts\portal_test.py   # 客户中心 51 项
..\.venv\Scripts\python.exe scripts\inspect_db.py    # 打印各表行数
```

两个自检脚本都用 `django.test.Client` 在内存里发请求，**不需要额外启动服务**，覆盖内容：

| 脚本 | 覆盖重点 |
| --- | --- |
| `smoke_test.py` | 未登录拦截、验证码、登录成功/失败、7 个页面渲染、11 个接口、字段级 JSON 校验、公开查询命中与无匹配、天数与金额计算、经办人关联、时段重叠拦截、状态流转、房间数与床位上限、按日期查占用、占用不超容量、预约总量上限与恢复、Excel 导入与判重、模板下载、住址导出（表头/筛选/缺住址）、搜索与分页 |
| `portal_test.py` | 未登录跳转、新手机号注册、住址写入档案、老客户凭宠物名绑定、重复账号与已注册手机号拦截、验证码登录、角色互踢、资料自助修改、房位与容量显示、自助新增宠物与重名拦截、自动分房、金额计算、达上限拦截、提醒生成与未读数、房位接口、按日期切余位、重复预约拦截、自助取消与重复取消拦截、免费取消退全款、超时取消标记 `late` 不退、未到店标记与不退款、未到店不占额度 |

测试会往当前数据库写入临时数据并在结束后清理，建议先跑 `seed_demo` 再执行；对真实业务库执行前请自行备份。

---

## 任务书要求对照

| 任务书 9 项要求 | 实现位置 |
| --- | --- |
| ① 登录 + 图片验证码 + 密码加密 + Session + 认证中间件白名单 | `core/views.py`（`login_view` / `captcha_view`）、`core/captcha.py`、`core/middleware.py`、`settings.LOGIN_EXEMPT_PATHS` |
| ② 模板继承 + 下拉导航 + 静态资源 | `templates/base.html`（`{% block %}` + 侧边导航 + `{% static %}`）、`settings.STATICFILES_DIRS` |
| ③ 基础数据弹窗 Ajax CRUD | `templates/owners.html|pets.html|rooms.html|services.html`（Bootstrap Modal）+ `archive/views.py` 的 list / save / delete |
| ④ 自定义分页（省略号）+ 搜索翻页保留 + ≥2 个 ModelForm + 日期控件 | `core/pagination.py`（`build_page_range`）、各列表接口 `?page=&q=`、`archive/forms.py` 4 个 ModelForm、`PetForm.birthday` / `BookingForm` 用 `type="date"` |
| ⑤ ModelForm 校验返回字段级 JSON + 统一结构 | `core/responses.py`（`ok` / `fail` / `form_errors`） |
| ⑥ 业务记录带 choices 状态 + 自动关联登录用户 + 外键 | `booking/models.py` 的 `Booking`（5 状态 choices、`created_by`、宠物/房间/服务三外键）；`booking/views.py` 保存时写经办人 |
| ⑦ 独立统计页 + Ajax 真实聚合 + ≥2 种 ECharts | `stats/views.py`（`TruncMonth + Count`、`values + annotate`）；`templates/stats.html` 4 张图（折线 / 饼 / 柱 / 环形玫瑰） |
| ⑧ MEDIA 配置 + ImageField Ajax 上传 + 列表预览 | `settings` 的 `MEDIA_URL/MEDIA_ROOT`、`Pet.photo`、`pets.html` 的 `FormData` 上传 + `FileReader` 预览 + 缩略图 |
| ⑨ openpyxl 批量导入 + 重复判断 | `archive/importers.py`（手机号 + 宠物名判重、逐行报错）、`archive/views.py` 的 `pet_import` / `pet_template_open` |

额外的加分实现：按日期查看房间占用（杜绝假满）、预约三重校验、天数金额自动计算、客户免登录查询、客户自助中心、客户预约待办提醒、店员站内提醒、住址一览导出、客户侧实时房位、双角色隔离、三道上限、108 项自检。

---

## 常见问题

**1. 报 `NotSupportedError: MySQL 8.4 or later is required`？**

用了 Django 6.x + MySQL 8.0。本项目 `requirements.txt` 锁的是 `Django==5.2.*`，请用 `.venv` 里的解释器，不要用系统里其他 Django 版本。

**2. 报 `Access denied for user 'root'@'localhost' (1045)`？**

`petcare/.env` 的 `PET_DB_PASSWORD` 不对，或 MySQL 服务没启动。检查：`Get-Service | Where-Object {$_.Name -like "mysql*"}`。

**3. 报 `Unknown database 'petsitter'`？**

Django 的 `migrate` 只建表不建库。先执行 `scripts/create_db.py`，或手工 `CREATE DATABASE petsitter ...`。

**4. 验证码看不清 / 一直提示验证码错误？**

点图片刷新。验证码一次性消费，输错后必须重新取图再提交。

**5. 上传的照片看不到？**

`DEBUG=True` 时媒体文件由开发服务器提供（`urls.py` 末尾已映射 `/media/`）；`media/` 目录不入库，换机器后旧照片不会跟着走。

**6. 客户的预约明明还有床位，为什么提交被拒？**

三个可能：该宠物在所选时段已有未结束预约；自动分配的房型在该时段已满（看页面上的实时余位）；未完成预约总量达到 `PET_MAX_BOOKINGS`。

**7. 房间显示「占用 2 / 容量 2」但今天其实没客人？**

看房间页顶部的日期选择器——占用是按**选定日期**统计的，切回今天即可；「另有 N 单在别的日期」不会算进当天占用。

**8. 客户注册时提示「请填写一只名下宠物的名字」？**

该手机号在门店已有档案但还没绑账号，说明是老客户。填一只该手机号名下真实存在的宠物名即可完成归属验证；填错会提示「名下没有这只宠物」。

**9. `staff` 登录 Django 后台看不到数据？**

`seed_demo` 只把 `staff` 设为 `is_staff`（能登录后台），未授予模型权限。执行 `python manage.py createsuperuser` 建超级管理员后即可在 `/admin/` 管理全部模型。

**10. 端口 8000 被占用？**

`python manage.py runserver 127.0.0.1:8001`。

**11. 客户账号和店员账号怎么区分？**

店员账号 `is_staff`，从 `/login/` 进；客户账号必须绑定主人档案（`Owner.user`），从 `/portal/login/` 进。两者共用 Session，`RoleGuardMiddleware` 会按角色把对方区域重定向走。

---

## 已知限制

- 验证码、登录失败计数等都存在 Session / 内存里，适合单机演示，不适合多实例部署。
- `SECRET_KEY`、`DEBUG=True` 为开发配置，上线需改为环境变量并关闭 `DEBUG`。
- 媒体文件由 Django 开发服务器提供，生产环境应交给 Nginx 托管 `/static/` 与 `/media/`。
- 「打开导入模板」使用 Windows 的 `os.startfile`，仅支持本地 Windows 演示环境；其他系统请手动打开项目根目录的 `宠物批量导入.xlsx`。
- 统计接口为实时聚合，门店数据量小足够；数据量增大后需要加缓存或汇总表。
