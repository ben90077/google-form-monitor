# Google 表單數據監測

繁體中文 Streamlit 儀表板，固定讀取管理者設定的多份 Google 表單回覆試算表，合併後顯示彙總指標與圖表。訪客不能輸入其他試算表、上傳 CSV、查看逐筆回覆或下載資料。頁面開啟期間每 30 秒自動檢查一次。

## 啟動

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## 連結多個 Google 表單

1. 在每個 Google 表單「回覆」頁籤建立或選擇回覆試算表。
2. 在每份試算表選擇「檔案 → 共用 → 發布到網路」，發布包含回覆資料的工作表。
3. 在管理者的 Streamlit Secrets 設定中加入各份試算表網址與顯示名稱。

合併時會依欄位名稱對齊資料；相同欄位可一起分析，不同欄位會保留為不同欄。建議各表使用相同的欄位名稱，尤其是回覆時間欄。資料每 30 秒檢查一次，也可按「重新整理資料」。發布到網路的工作表原始內容可能被其他人取得；若回覆含個資或不可公開，請勿使用此連接方式。

## 部署成固定資料檢視頁

部署到 Streamlit Community Cloud 後，在 App settings → Secrets 設定管理者的試算表名稱與網址：

```toml
[GOOGLE_SHEETS]
"每日回報" = "https://docs.google.com/spreadsheets/d/試算表ID/edit?gid=工作表ID"
"活動滿意度" = "https://docs.google.com/spreadsheets/d/另一個試算表ID/edit?gid=工作表ID"
```

不要把 secrets 設定貼入 GitHub 程式碼儲存庫。此版本的訪客只能查看彙總結果，無法改資料來源。此連接方式仍需要將每份工作表發布到網路；發布的原始工作表資料可能被其他人取得。
