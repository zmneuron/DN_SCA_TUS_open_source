# DN-TUS Cell Response Evidence Assets

本目录记录截至 **2026-07-16** 的三类齿状核/外侧小脑核细胞超声证据审计。

## 主要文件

- `literature_inventory.csv`：49 篇人工纳入的核心文献及可迁移边界。
- `response_evidence_matrix.csv`：三类 DN 的证据状态和 candidate 门。
- `screening_decisions.csv`：PubMed 宽检索记录的纳入/排除决定。
- `search_sources.csv`：PubMed、CrossRef、OpenAlex 的检索式、日期和原始响应 hash。
- `references.bib`：核心文献 BibTeX。
- `experimental_template/`：未来直接实验的数据采集表和规范。
- `source_data/`：原始 API 响应，不包含人为填造实验数值。

## 当前结论

三类细胞均为 `blocked_missing_dn_cell_data`。区域级深部小脑核超声研究存在，但没有纳入研究同时满足细胞类型明确、声学参数充分和 subtype-resolved pre/during/post 电生理响应三个条件。因此 `assets/calibration/dn_tus/` 下的三张响应表只有表头，不能用于 registry candidate 或网络参数迁移。
