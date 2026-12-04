# 簡轉繁(S2T Selection)

在 Windows 任何程式中,選取簡體中文後按下快速鍵,即時轉換為**臺灣繁體中文**(含臺灣慣用詞彙,例如「软件」→「軟體」、「内存」→「記憶體」)。

<img src="assets/icon.png" width="96" alt="icon">

## 功能

- **v1.1 繁轉簡**:第二個快速鍵(預設 Ctrl+Alt+S)把選取的繁體轉成簡體,連用語一起換(軟體→软件、記憶體→内存;OpenCC `tw2sp`)。兩個快速鍵都在同一個設定視窗。

- 全域快速鍵:選取文字 → 按快速鍵 → 原地替換為繁體,並自動還原你原本的剪貼簿內容。
- 快速鍵可自行設定,並以 Windows 實際註冊結果偵測是否與其他常駐程式衝突;也可一鍵自動尋找可用組合。
- 常駐於系統匣;再次開啟程式(雙擊 exe)會直接叫出設定視窗。
- 可選擇開機自動啟動。
- 轉換引擎為 [OpenCC](https://github.com/BYVoid/OpenCC)(使用 `s2twp` 設定:簡體 → 臺灣正體,含詞彙轉換)。

## 使用方式

1. 到 [Releases](../../releases) 下載 `S2T_Selection.exe`(或自行打包,見下方)。
2. 執行後,系統匣會出現「繁轉中」圖示,並彈出通知提示目前的兩個快速鍵。
3. 在任何程式選取簡體文字,按下快速鍵即可。
4. 雙擊系統匣圖示,或再次執行 exe,可開啟設定視窗。

### 找不到系統匣圖示?

Windows 11 預設會把新程式的圖示收進工作列右下角的 **^** 裡。要讓它常駐顯示:
**設定 → 個人化 → 工作列 → 其他系統匣圖示**,將「S2T_Selection」開啟。

## 自行打包 exe

方式一:在 Windows 上雙擊 `build_exe.bat`(需先安裝 Python 3.9 以上),成品位於 `dist\S2T_Selection.exe`。

方式二:使用 GitHub Actions(不需在本機安裝任何東西)

- 到儲存庫的 **Actions → Build Windows exe → Run workflow**,完成後在該次執行頁面下載 Artifact。
- 或建立 `v1.0.0` 這類 tag,工作流程會自動把 exe 發佈到 Releases。

## 從原始碼執行

```
pip install -r requirements.txt
pythonw s2t_selection.py
```

## 注意事項

- 若目標程式以系統管理員身分執行,本程式也需以系統管理員身分執行,快速鍵才會作用。
- 若某軟體只在自己的視窗內使用某個快捷鍵,Windows 不會回報衝突;本程式註冊成功後,該組合會優先由本程式處理。建議使用三個修飾鍵的組合(例如 Ctrl+Alt+Shift+T)。
- 單檔 exe 且會模擬鍵盤輸入,部分防毒軟體可能誤報,必要時請加入排除清單。
- 設定檔位於 `%APPDATA%\S2TSelection\config.json`。
- 本專案使用的第三方套件(pyperclip、opencc-python-reimplemented、pystray、Pillow)各自依其授權條款提供。
