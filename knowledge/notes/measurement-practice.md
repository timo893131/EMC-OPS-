# 量測實務：預掃、最終量測與 Margin

## 流程
1. 預掃（prescan）用 PK 偵測器快速掃整個頻段，水平與垂直極化各一次。
2. 找出接近或超過限值的峰。
3. 對這些峰做最終量測（final measurement）：RE 調整天線高度與轉台角度取最大值，再用 QP（1 GHz 以下）或 AV／PK（1 GHz 以上）讀值。
4. 以最終讀值判定，Margin = 限值 − 量測值，正值代表低於限值。

EN: A prescan sweeps the whole band quickly with the PK detector, once in horizontal and once in vertical polarization; peaks near or over the limit then get a final measurement (for RE, maximise over antenna height and turntable angle, then read QP below 1 GHz or AV/PK above 1 GHz); the verdict uses the final readings, with margin = limit − measured, positive meaning below the limit.

## 判定規則（本系統）
- FAIL：任一最終 QP 或 AV 讀值超過限值。
- NEEDS_QP：PK 峰超過 QP／AV 限值，但該頻點沒有最終量測，需要複測。
- MARGINAL：最小 Margin 小於 guard band（預設 3 dB）。
- PASS：以上皆非。

EN: Verdict rules in this system: FAIL if any final QP or AV reading exceeds its limit; NEEDS_QP if a PK peak exceeds the QP/AV limit but has no final measurement and must be re-measured; MARGINAL if the minimum margin is below the guard band (default 3 dB); otherwise PASS.

## Guard band 的意義
實驗室間的量測不確定度（measurement uncertainty）可達數 dB，產品間也有差異。內部規範通常要求至少 3 dB 以上的餘裕，量產前更保守。

EN: Measurement uncertainty between labs can reach several dB and units vary, so internal rules usually require at least 3 dB of margin, and more before mass production.

## 常見錯誤
- 只看 PK 預掃就宣告 FAIL，忽略 QP 可能通過。
- 忘記校正因子（天線因子、纜線損耗），本系統假設資料已校正。
- 限值表版本錯誤；限值必須以正式標準核對。

EN: Common mistakes: declaring FAIL from the PK prescan alone when QP might pass; forgetting correction factors (antenna factor, cable loss) — this system assumes data are already corrected; using the wrong version of a limit table — limits must be checked against the official standard.
