# 四方坪，灯亮之前

**基于本地开源大模型与向量检索的长沙四方坪美食地图**

想吃什么、能吃多辣、愿意花多少钱，都会改变一条美食路线。这个项目先排除超预算和超出辣度上限的门店，再根据口味排序。点开推荐可以看到各项得分，预算允许时还会补一站附近的不同品类。

[下载公开版 ZIP](https://github.com/lcccy5/sifangping-food-map/archive/refs/heads/main.zip) · [推荐算法](src/recommend.py) · [地图模板](web/template.html) · [测试](tests/) · [MIT 许可证](LICENSE)

## 先试一条路线

下载并解压仓库，双击 **demo.html**。把“微辣牛肉米粉”的预算从 30 元降到 20 元，观察第二站如何变化。再把上限调到 8 元，看看没有合适候选时页面怎样回应。

![七家虚构门店组成的离线演示，调整偏好即可比较预算内的路线](preview.png)

公开演示使用七家虚构门店、相对坐标和手写扩展词。默认的示意向量由归一化汉字频数构成，方便离线检查交互逻辑。只有开启下面的本机模型选项才会给示例计算语义嵌入。示例不用于导航或课程实验结论。

使用 Python 3.11 或更高版本。离线演示和单元测试只依赖标准库。

~~~sh
python demo.py
python -m unittest discover -s tests -v
~~~

安装 Ollama 并在本机启动服务后，可选用真实嵌入生成演示。以下命令会重写本地的 `demo.html`。

~~~sh
ollama pull qwen3-embedding:0.6b
python demo.py --ollama
~~~

## 怎样推荐

1. 统一文本、过滤无效价格与坐标、按规范化店名和地址去重。门店信息取自结构化记录。
2. 课程项目使用 [Qwen3-VL 2B](https://ollama.com/library/qwen3-vl:2b) 提取口味要求，并结合插画与地方文化材料生成导语。画面识别结果不写入价格、地址或菜单。
3. 用 [Qwen3-Embedding 0.6B](https://ollama.com/library/qwen3-embedding:0.6b) 对需求和门店描述生成向量。语义分按原句与改写句余弦相似度的 6∶4 加权值计算。总分由语义 52 分、字面匹配 13 分、辣度 17 分、食材或品类 10 分、预算余量 8 分组成。
4. 从首位结果出发，在两公里直线范围内挑选不超预算的第二站。若没有合适选项，保留一站。直线顺序仅供规划，分量、实时价格与实际步行路线需另行确认。

## 代码索引

| 文件 | 作用 |
| --- | --- |
| [main.py](main.py) 和 [src/](src/) | 调用本机模型、处理数据、计算向量、排序与离线回测 |
| [serve.py](serve.py) 和 [web/template.html](web/template.html) | 本机自由文本查询与互动地图 |
| [checklist.py](checklist.py)、[evidence.py](evidence.py) 和 [web_review.py](web_review.py) | 记录人工核验，检查摘录与清洗表是否一致 |
| [factcheck.py](factcheck.py) 和 [extension.py](extension.py) | 比较有无资料、模拟来源冲突、补充需求与价格波动 |
| [fieldwork.py](fieldwork.py) | 生成匿名盲评问卷与本地汇总工具 |

## 课程材料复算

真实门店数据仅限课程研究。公开仓库不包含个人信息、课程数据、用户反馈、问卷答卷、模型缓存或含这些信息的完整报告。**持有课程提交包的读者**可直接使用包内的 `project` 目录，或把其中的 `data/`、`assets/`、`results/` 复制到本仓库的本地工作副本。以下命令在有这些材料时使用。

~~~sh
python web_review.py
python checklist.py
python main.py
python extension.py
python evidence.py
python fieldwork.py
~~~

第一条命令读取课程包内的 `data/web_capture.json`，对照原始网页字段和清洗表，生成 `results/web_review.csv`。程序在分店、网址和证据都能对应时关联记录。自动比对相符不会产生人工核验结论。人工记录只反映所核对资料的范围，平台人均不能当作当日实付。

其余命令依次生成核验页、地图与七种方法的对照表、补充实验、来源字段比对表和盲评工具。公开模板移除了与个人反馈相关的文案。主指标包括首位命中、前三命中、nDCG@3 和约束违规次数。开发集用于检查规则的得失，不能用来估计当地居民满意度。自动比对也无法代替人工核实。

重建模型缓存前请先备份本地结果。两个模型均安装完成后，用 `python main.py --refresh` 和 `python extension.py --refresh` 重算。`python factcheck.py`、`python extension.py --conflict` 分别运行字段对照和来源冲突实验。运行 `python serve.py` 后访问本机 127.0.0.1 的 8787 端口即可输入新的口味需求。

## 许可与来源

公开代码与随附示例采用 [MIT License](LICENSE)。模型权重与课程私有材料未随本仓库分发。课程地图道路数据署名 [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)，遵循 [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/)。公开演示只使用自绘街区示意图。
