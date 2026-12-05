# 重工驗證（rework verification）流程

## 為什麼要做前後比對
改板或加零件後，目標頻點改善了，但別的頻點可能變差，或量測條件不同造成誤判。前後比對要在相同設定下進行：同一個測試場地、同樣的纜線擺放、同樣的 EUT 工作模式。

EN: After a board change or added part the target frequency may improve while others get worse, or different test conditions may mislead; compare before and after under the same setup: same test site, same cable layout, same EUT operating mode.

## 步驟
1. 記錄改善前（before）的量測 run，作為 parent_run_id。
2. 一次只改一個變因，例如只加磁珠，方便歸因。
3. 重新掃描得到改善後（after）的 run。
4. 用比對頁檢查：最差 Margin 變化、逐頻點 Δ dB、新增與消失的峰。
5. 輸出驗證報告（HTML／PDF），附檔案 SHA-256 以便追溯。

EN: Record the before run as the parent_run_id; change only one variable at a time (e.g. only add a ferrite bead) so the effect can be attributed; rescan to get the after run; check the worst-margin change, per-frequency Δ dB and new or disappeared peaks on the compare page; export the verification report (HTML/PDF) with file SHA-256 hashes for traceability.

## 解讀 Δ dB
- 窄峰位置的 Δ 才有意義；底噪區域的 Δ 主要是量測雜訊，±2 dB 很常見。
- 改善量小於量測重複性（repeatability）時不要過度解讀，最好重測一次。

EN: Only the Δ at narrow peaks is meaningful; in the noise floor the Δ is mostly measurement noise and ±2 dB is common. Do not over-read an improvement smaller than the measurement repeatability; re-measure instead.

## 寫成案例
把現象、頻率、懷疑來源、對策與改善量記入案例庫，之後同類問題可以直接搜尋到。

EN: Record the symptom, frequencies, suspected source, actions and improvement in the case library so similar problems can be found later.
