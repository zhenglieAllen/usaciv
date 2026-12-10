# 一年的刷新：照着这份单子做

这份单子是 2026 年这三个月刷出来的经验。**照着做就行**，别重新踩一遍坑。

一句话的流程：

```
找地址 → 下载 → 读数 → 人复核 → 写回 config → 构建 → 检查 → 发布
```

每一步的命令、每一步的坑，都在下面。

---

## 0. 先搞清楚：哪些数不由公报说了算

这一条排在最前面，因为它决定了你**不用**在公报里找哪些数。

`pipeline/core/stats.py` 里的 `CALIBER_GUARD`：

| 指标 | 谁说了算 | 为什么 |
|---|---|---|
| `road_km` 公路里程 | 《中国统计年鉴》分省口径 | 各省公报取整，且与年鉴口径本就不同 |
| `railway_km` 铁路营业里程 | 《中国统计年鉴》分省口径 | 同上 |
| `port_throughput` 港口货物吞吐量 | 交通运输部《港口货物、集装箱吞吐量》 | 各省公报有的只报沿海、有的报全省所有港，不是一回事 |
| `water_resources` 水资源总量 | 水利部《中国水资源公报》表6 | 浙江的公报报的是**多年平均**，不是那一年的数 |

这四项**不采信省公报里的数**，也不写回 config（`pipeline promote` 里有护栏）。
它们的数由 `pipeline/sources/mot_ports.py` 与 `pipeline/sources/water_bulletin.py`
两个数据源提供——**一年一次换 PDF 地址**（见第 6 步）。

其余 24 项指标：各省自己的公报说了算。

---

## 1. 找地址

今年的公报地址记在 `pipeline/config/bulletins.json`（省）与
`pipeline/config/city_bulletins.json`（市）。**往年**的时间轴地址记在
`pipeline/config/history_urls.json`。

新的一年要补两样：

1. 今年这一份（省、市）：加进 `bulletins.json` / `city_bulletins.json`；
2. 往年往前推一年：加进 `history_urls.json`。

找地址这件事没有工具能代劳，靠人或子代理。提示词模板在
**`tools/find_history_urls.md`**——把它发给代理，把「你要做什么」那几行填上。
子代理找回来的地址**不能直接用**，要逐条实抓校验：

```bash
python3.12 tools/check_history_urls.py --dry-run              # 校验 config 里已有的
python3.12 tools/check_history_urls.py --merge 代理交回来的.json --dry-run   # 校验新的
python3.12 tools/check_history_urls.py --merge 代理交回来的.json             # 并进去
```

抓不到的**不进 config**：时间轴上宁可缺一段，也不放一条打不开的地址。

---

## 2. 下载

```bash
python3.12 -m pipeline fetch            # 全部数据源
python3.12 -m pipeline fetch province_bulletins --force   # 只刷公报
```

下载缓存在 `data/raw/<数据源>/`，`manifest.json` 记着每个文件的地址、
sha256 与取回时间。**raw 不入库**（342 MB），CI 上没有，所以依赖 raw 的测试
在 CI 里是 skip 的。

---

## 3. 读数（规则引擎）

```bash
python3.12 -m pipeline process province_bulletins
```

规则在 `pipeline/sources/province_bulletins.py` 的 `RULES` 里。一条规则 =
指标词 + 单位 + 口径护栏。**规则读不出来**，有六种原因，各有各的治法：

| 症状 | 治法 |
|---|---|
| 公报没给这个数 | 认了。config 里那个数留着，面板照实标年份 |
| 公报只给增长率或占比 | 规则不做除法，读不出来。认了 |
| 公报给的是另一个口径 | 加护栏（`forbid` / `forbid_re` / `forbid_after` / `strict_forbid` / `forbid_in_clause` / `forbid_near_re`），把那个数挡在门外 |
| 同一句里有两个数，要的是带限定词的那个 | 加 `prefer_qualified` 一类的开关，或改 `indicator` 的正则 |
| 表格读不出结构 | 表格是图片，或者 PDF 的表格是画出来的（`pipeline/core/pdftable.py` 按版面位置读） |
| 公报是扫描件 | 没有文字层，**一个数也读不出来**，只能人工（广东 2025 年那份就是） |

改完规则，**快照要重新生成**，否则测试会红：

```bash
python3.12 tests/make_mined_bulletins_fixture.py
git diff tests/fixtures/mined_bulletins.json    # 这个 diff 要人看
```

---

## 4. 人复核

```bash
python3.12 -m pipeline promote              # 报出要写回什么（不改）
python3.12 -m pipeline promote --cities     # 城市档案
```

输出分两类：

- **要写回的**：新年份的数，附着它被读出来的那一句原文。看过之后再
  `python3.12 -m pipeline promote --apply`。
- **同年冲突**：与 config 里那个数**同一年却不一样**。这多半是某一边口径错了，
  **不覆盖，人来判**。判完了用 `--take-mined=省:指标` 指定以读出来的为准，
  或者 `--skip=省:指标` 指定保留 config 里的。

**四道闸门里的第一道在这儿**：写回的东西是「人工核对过的数」，是整个项目的
验收标准。所以写回之前，每一条都要看一眼原文。

---

## 5. 构建与检查

```bash
python3.12 -m pipeline build --force
python3.12 -m pipeline check                # 数据闸门：有 FAIL 才退出非零
python3.12 -m unittest discover -s tests    # 568 项 Python 测试
node --test tests/js/*.test.js              # 120 项 JavaScript 测试
```

`pipeline check` 报 WARN 是正常的（某些图层覆盖率低），**FAIL 才挡发布**。

---

## 6. 换部委的 PDF（一年一次）

两个数据源的地址是写死在源码里的（PDF 的 URL 每年换）：

| 文件 | 常量 | 到哪找 |
|---|---|---|
| `pipeline/sources/mot_ports.py` | `PDF_URL` | `https://xxgk.mot.gov.cn/jigou/zhghs/` —— 2025 年那期叫《2025年港口货物、集装箱吞吐量》（不再写「12月」），2026-01-30 发布 |
| `pipeline/sources/water_bulletin.py` | `PDF_URL` | `http://www.mwr.gov.cn/sj/tjgb/szygb/` —— 2025 年那期 2026-06-29 发布，112 MiB，42 页，表6 在第 18 页 |

换了地址之后：

```bash
python3.12 -m pipeline fetch mot_ports --force
python3.12 -m pipeline process mot_ports
python3.12 -m pipeline fetch water_bulletin --force
python3.12 -m pipeline process water_bulletin
```

**注意**：
- 港口表 2025 年那期的版面与 2024 年一样分沿海、内河两块，**没有「某省合计」
  那一行**。一个省在两块里都出现时，全省合计取原文那两行相加（两个操作数都
  写进注记，标 `derived`）。别按「新版有各省合计」去写解析器。
- 水资源公报整本 112 MiB，**只铺开第 18 页**（`pdftext.page_cells`）。
  列读串了会破「总量 = 地表 + 不重复地下水」这条恒等式，所以逐行验一遍——
  它就是「列没读串」的检查。

---

## 7. 发布

```bash
git commit && git push          # 推上去，Actions 自动发布
python3.12 -m pipeline publish  # 临时要发一次：手动触发同一个工作流，并等它跑完
```

CI 的三道闸门：Python 测试、JavaScript 测试、`pipeline check`（FAIL 就不发）。
手动发布**不比自动发布宽松**——本地先跑同样的三道。

---

## 8. 这三个月踩过的坑

### 政府网站那一层

- **TLS 握手失败**（`bad ecpoint` / `tlsv1 unrecognized name`）：深圳、广西、
  广东人民网的站会这样。**改用 `http://`**。
- **412**：成都的统计站对脚本请求返回 412。换个来源（媒体转载）。
- **反爬**：合肥的站用**加速乐**（`jsl_clearance`），两段式：第一段是一句
  算术，算出一个 cookie；带上 cookie 再请求，拿到第二段混淆过的 JS，跑它又
  得到一个 cookie；两个 cookie 一起带上、**还要 Referer**，服务器才给正文。
  第二段是混淆过的 JavaScript，纯标准库的 Python 跑不了，借 `node` 跑。
  （合肥那个站 2026 年 6 月起直接返回 521 了。）
- **GBK 编码**：页面是 GB18030 的，`grep` 之前先
  `iconv -f gb18030 -t utf-8`。
- **正文在附件里**：广州 2020/2021 那两年的公报正文是 `.doc` 附件，
  **地址要指向附件本身**，不能指向栏目页（栏目页读出来是一片空）。
- **表格是图片**：有些省把表格截图放进正文（广州的用电量、昆明的磷矿石），
  机器读不出文字，只能人工看图逐行核对——config 里那条的 note 要写明
  「表是图片，人工逐行核对」。
- **扫描件 PDF**：没有文字层，一个数也读不出来（广东 2025 年那份）。

### PDF 那一层

- **Adobe-GB1 的 CID**：公报纸面是中文，PDF 里的字体编码是 Adobe-GB1，
  字符代码不是 Unicode。要靠字体里的 **ToUnicode CMap** 反查。
- **CMap 的 bfchar 与 bfrange 必须分开读**。混着读会把一段 range 的尾和下一段
  的头读成一条记录，凭空多出几万个条目——而且**读出来的文本看着还挺像人话**，
  不容易发现。（`pipeline/core/pdftext.py` 的 `_parse_cmap` 现在按块读。）
- **子集字体没有 cmap 表**：CMap 反查这条路走不通（广东 2025 那份的子集字体
  名带 `GBK-EUC-H`，但里面没有 cmap 表；macOS 的 CoreText 也读不出来）。
  这种只能换源——用转载的那一份。
- **表格是按版面位置画的**：每个数字各占一段，千分位用空格分开，增速紧跟
  数字后面。按字符流读会得到「25073」和「-2.5」拼在一起的数。
  `pipeline/core/pdftable.py` 按位置读。
- **PDFKit 渲图**：人工看图核对时用 `/System/Library/Frameworks/PDFKit.framework`
  把某一页渲成 PNG（Objective-C，一行 `run` 就能编）。

### 合并那一层

- **同年不动**：新年份顶掉旧年份，同一年的不动——config 里那个数是核对过的。
- **合并口径要统一走同一个函数**（`merge_bulletins` / `merge_newer`）。
  图层与省档案各写一套合并，结果就是**图上一个数、档案里另一个数**。
  （港口那一项就是这么出了三年的岔子：图层用交通部 2024 年的 14 个省，
  档案用省公报 2025 年的 15 个省。）
- **口径守卫**：`CALIBER_GUARD` 里的指标，公报里读出来的数不采信。

---

## 9. 收尾自查

- [ ] `python3.12 -m unittest discover -s tests` 全绿
- [ ] `node --test tests/js/*.test.js` 全绿
- [ ] `python3.12 -m pipeline check` 没有 FAIL
- [ ] `python3.12 -m pipeline verify` 抽查若干条数（它会实抓引用的页面，
      确认那个数真的在原文里；`--only metric` 可以只查某几项）
- [ ] `tests/fixtures/mined_bulletins.json` 的 diff 被人看过
- [ ] README 里的覆盖度数字（省/城市各有几个指标、几个 2025 年、几个还停在
      旧年份）与 `pipeline check` 的实测一致
- [ ] 提交说明写的是「做了什么、为什么」，不是「改了若干文件」
