# 時脈諧波（clock harmonics）除錯筆記

## 現象
輻射（RE）掃描出現等間距的窄峰，間距等於某個時脈頻率，例如每 25 MHz、48 MHz 或 100 MHz 一根。方波時脈的奇次諧波（odd harmonics）通常比偶次強，因為理想 50% duty cycle 的方波只含奇次成分；duty cycle 偏離 50% 時偶次諧波會變明顯。

EN: Radiated (RE) scans show evenly spaced narrow peaks whose spacing equals a clock frequency, e.g. every 25, 48 or 100 MHz. Odd harmonics of a square-wave clock are usually stronger than even ones, because an ideal 50% duty-cycle square wave has only odd components; even harmonics grow when the duty cycle departs from 50%.

## 如何確認來源
1. 用 EMC LabOps 的諧波推測（harmonic source candidates）找出 f = n × f0 的候選時脈，次數 n 越小越可疑。
2. 用近場探棒（near-field probe）沿時脈走線、晶振與連接器掃描，找最強點。
3. 暫時關閉或改變該時脈（BIOS 設定、換晶振頻率），觀察峰是否消失或移動。

EN: Use the harmonic source candidates to find clocks with f = n × f0 (a lower order n is more suspicious); scan the clock trace, crystal and connectors with a near-field probe to find the strongest point; temporarily disable or change the clock (BIOS setting, different crystal) and see whether the peak disappears or moves.

## 常見對策
- 時脈源端加串聯阻尼電阻（series damping resistor，22–33 Ω）減緩邊緣速率（edge rate）。
- 加鐵氧體磁珠（ferrite bead）與小電容形成 RC/LC 濾波，注意不要破壞訊號完整性。
- 走線改到內層並緊鄰完整參考地平面，避免跨越分割平面（split plane）。
- 縮短走線、遠離板邊與 I/O 連接器，避免耦合到纜線（cable）上變成天線。
- 開啟展頻時脈（spread spectrum clocking, SSC），見 `spread-spectrum.md`。

EN: Add a series damping resistor (22–33 Ω) at the clock source to slow the edge rate; add a ferrite bead and small capacitor as an RC/LC filter without breaking signal integrity; route on an inner layer next to a solid reference plane without crossing split planes; keep traces short and away from the board edge and I/O connectors so they do not couple onto cables; enable spread spectrum clocking (SSC).

## 驗證
重工（rework）後重新掃描，用比對功能確認目標諧波的 Δ dB，同時確認沒有新增的峰。

EN: After rework, rescan and use the compare view to confirm the Δ dB of the target harmonic and that no new peaks appeared.
