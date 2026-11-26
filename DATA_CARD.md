# Data Card

## Canonical scaffolds

- `assets/scaffolds/dentate_nucleus_20260107.hdf5`：Normal condition-specific scaffold。
- `assets/scaffolds/dentate_nucleus_20260108SCA.hdf5`：SCA condition-specific scaffold。

两者并非完全 matched connectome。成功读取或重建 scaffold 只证明结构可用，不证明单参数因果。

## Morphologies

- `PurkinjeCell.swc`：来源和许可未完成，公开发布阻断。
- `dcn_p.swc`：MouseLight/Janelia AA1021，作为 reduced DN_E proxy。
- `dcn_I.swc`：NeuroMorpho/Jaarsma 114649，rat non-dentate-specific inhibitory proxy。

## Calibration

`assets/calibration/` 仅包含主线读取的小型 PySONIC/NICE recruitment、equivalent-current 和 PC lookup 文件。851 MB 通用 lookup 缓存未纳入模型闭包。

## Reference evidence

`assets/reference/` 只保存四状态主线和 DN25、DN26、DN30、DN31、DN56–DN59 的小型 summary。历史 H5、重复数据、图像和调参缓存不属于发布包。

所有资产以 `assets/ASSET_MANIFEST.json` 和根目录 `SHA256SUMS` 校验。

