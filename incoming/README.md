# 《報告教練》新集數投遞區（Muse 專用）

**Muse 畫完新集數、教練點頭同意後，只要把整張 2×3 六格原圖丟進這個資料夾即可！**

- **檔名格式**：`ep<集數>_<標題>.png`（支援 `.png` / `.jpg` / `.webp`）
  - 範例：`ep8_開會先講結論.png` 或 `ep13_指令要講清楚.webp`
- **禁止動作**：不要改 `index.html`，也不用自己切 6 格！
- **自動化流程**：推上 `Coach1973/report-coach` 後約 3 秒內，Mac 端 Webhook 會自動接手轉檔、精準切出 6 張獨立高清單格圖、更新 `episodes.json`、清掉本區原圖，並同步上架到正式網址：
  https://event.bymyway.com/curated/report-coach/
