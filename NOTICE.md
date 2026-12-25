# 第三方许可

[LICENSE](LICENSE) 只覆盖本仓库自己的程序、测试和文档。下面这些组件保留原许可，不因本仓库的 MIT + No Capture (MITNC-1.1) 许可而改变。

| 组件 | 许可 | 在本项目中的位置 |
| --- | --- | --- |
| [BeatNet](https://github.com/mjhydri/BeatNet) `81cedd4beeb7235262db80969a0c9ce9a48a0ed4` | CC BY 4.0 | 运行时依赖。模型权重随该包安装，不放进本仓库 |
| [madmom](https://github.com/CPJKU/madmom) 0.16.1 程序代码 | BSD | 在线 DBN 节拍解码 |
| madmom `models/` | CC BY-NC-SA 4.0 | 随 madmom 安装附带。检测路径不加载这些模型文件 |
| Three.js r180 | MIT | `beatdemo/avatar/vendor/`，许可见 `LICENSE-three.txt` |
| RobotExpressive | CC0 1.0 | `beatdemo/avatar/models/RobotExpressive.glb`。作者 Tomás Laulhé，Don McCurdy 修改 |

BeatNet 使用时需要保留署名。madmom 的模型文件禁止商业使用；若商业产品要使用这些模型或其衍生技术，需另行联系原作者。本项目只调用 madmom 的在线 DBN 解码代码。

RobotExpressive 的原说明见 `beatdemo/avatar/models/README.md`。Three.js 文件除 `GLTFLoader.js` 的一处本地导入路径外，保持上游内容。校验值见 `beatdemo/avatar/THIRD_PARTY.md`。
