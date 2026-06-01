# 接口故障值班大屏

将 HIS/医保/LIS/PACS 接口日志自动归类为「本院 HIS 故障/网络问题/对方系统问题/未知待查」，按影响范围排序，输出结构化工单到值班大屏，弱 LLM 辅助告警措辞生成。

## 核心模块

- **日志解析层**：支持 JSON、纯文本、HL7 v2.x、HTTP 请求/响应等多种格式
- **规则引擎 + 弱 LLM 分类层**：基于规则的分类引擎，置信度低于阈值时调用 LLM 辅助决策
- **影响评估引擎**：计算受影响操作数/患者数/超时率/严重程度
- **CLI 大屏渲染**：使用 Rich 库实现实时刷新的命令行大屏
- **FastAPI Web 接口**：可选 Web API，支持日志摄入、查询、统计

## 技术栈

- Python 3.11+
- Rich（CLI 大屏）
- FastAPI（Web API）
- Pydantic（数据模型）
- 支持 OpenAI/Anthropic LLM API（可选）

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 生成本地模拟数据
python data/simulator.py --count 100 -o data/sample_logs/

# 摄入日志
python -m fault_triage_dashboard intake data/sample_logs/

# 查看大屏
python -m fault_triage_dashboard status

# 生成报告
python -m fault_triage_dashboard report -o report.md
```

## 目录结构

```
fault-triage-dashboard/
├── src/
│   ├── parsers/          # 日志解析器
│   ├── engine/           # 分类引擎与影响评估
│   ├── cli/              # CLI 大屏
│   └── api/              # FastAPI Web 接口
├── data/
│   ├── sample_logs/       # 示例日志
│   └── web/              # Web 大屏前端
├── tests/                # 单元测试
└── config.yaml           # 配置文件
```

## 配置

编辑 `config.yaml` 配置规则库路径、LLM API 密钥、阈值参数等。

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |