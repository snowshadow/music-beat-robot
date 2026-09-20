# 本地资源来源

- 渲染器：Three.js，固定 `r180`（0.180.0），MIT；许可见 `vendor/LICENSE-three.txt`。
- 模型、骨骼与动作：Three.js 官方示例 RobotExpressive，作者 Tomás Laulhé，Don McCurdy 修改，CC0 1.0；原说明见 `models/README.md`。
- 上游固定目录：https://github.com/mrdoob/three.js/tree/r180
- GLTFLoader 仅将 `../utils/BufferGeometryUtils.js` 导入改为本地同目录路径，其余下载文件保持原样。
- 没有新增人物建模或重新生成模型；本项目实现节拍传输、动画变速、相位平滑校正和失锁收回。

SHA-256（本地保存版本）：

```text
047f5e5fb3bb6d378bd1df16ca6137f2a596c99b3a1b5690b4020c05aaf6f319  models/RobotExpressive.glb
fda7e946b8e0b5ab39b779206589e7a1079a22eb24efb89d7223e03fdfb1f751  vendor/BufferGeometryUtils.js
adbbafe8ce40416525b6be0ee5cac0d3782482bcf0122c8ca8ec1ffa77d3440b  vendor/GLTFLoader.js
eb077d2417f61d3e6d9264c317cabc4ea35769ed6b0ab533067292a550784c20  vendor/three.core.js
c8211c69345d2e9949dc7a8ac969380497aa0600a5a8ac6a459c8cd02dd9cb8a  vendor/three.module.js
```
