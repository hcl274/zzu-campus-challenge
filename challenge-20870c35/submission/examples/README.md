# 最小调用示例（示意输出，非正式案例结果）

- `input/`：虚构材料（Fe–N–C 催化剂）与约束的完整输入；按 README 的调用方式
  `python3 run.py --input input/ --task input/task.md --plan <work>/plan.json
  --work <work> --out output/` 可复现。
- `output/`：同输入下的示意文本产物（result.json / notes.md / qa.md / timing.json /
  timing.csv / evidence.json / tradeoffs.md / gain_report.json / deliverable.md）。
  **仅为示例**；正式三个案例、白板与评测结果由平台提供。result.json 中的
  `closure`（10 项闭环检查）与 `gain_report`（in-run A/B 自测）展示了可核验记录的形态。
- 完整渲染产物（talk.pptx / talk.pdf / talk_p*.png）见 GitHub 仓库
  `challenge-20870c35/examples/output/`（二进制成品不混入文本提交包）。
