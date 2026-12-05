# DC-DC 開關雜訊與傳導騷擾（conducted emission）

## 現象
傳導（CE）掃描在 150 kHz–30 MHz 出現開關頻率（例如 400 kHz）及其諧波的梳狀譜，常見 AV 讀值超標。電源 PFC 級（約 65 kHz）的諧波則集中在 500 kHz 以下。

EN: Conducted (CE) scans from 150 kHz to 30 MHz show a comb at the switching frequency (e.g. 400 kHz) and its harmonics, often failing on AV readings; the harmonics of a power-supply PFC stage (about 65 kHz) sit below 500 kHz.

## 差模與共模
- 差模（differential mode）雜訊在低頻段為主，靠 X 電容與差模電感濾除。
- 共模（common mode）雜訊經寄生電容流到地，高頻段為主，靠 Y 電容與共模扼流圈（CM choke）濾除。
- 用 LISN 搭配差模／共模分離器可以分辨主要成分。

EN: Differential-mode noise dominates at low frequencies and is filtered by X capacitors and differential-mode inductors; common-mode noise flows to ground through parasitic capacitance, dominates at high frequencies and is filtered by Y capacitors and common-mode chokes; a LISN with a DM/CM separator tells which one dominates.

## 對策
- 開關節點（switch node）加 RC 緩衝電路（snubber），抑制振鈴（ringing）。
- 縮小高 di/dt 迴路面積：輸入電容緊靠 MOSFET，回流路徑最短。
- 增加輸入濾波：加大 X 電容、增加共模電感值。
- 調整開關頻率或啟用展頻，讓諧波避開敏感頻段，但要注意效率與穩定度。

EN: Add an RC snubber at the switch node to damp ringing; shrink the high di/dt loop by placing the input capacitor right next to the MOSFET with the shortest return path; add input filtering (larger X capacitor, higher common-mode inductance); shift the switching frequency or enable spread spectrum to move harmonics away from sensitive bands, watching efficiency and stability.

## 判讀提醒
CE 的限值在 0.15–0.5 MHz 隨頻率對數下降（log 內插），邊界頻點取較嚴格的限值。QP 和 AV 都要看，AV 往往是真正的瓶頸。

EN: The CE limit falls with log frequency between 0.15 and 0.5 MHz (log interpolation) and the stricter limit applies at a boundary frequency. Check both QP and AV; AV is often the real bottleneck.
