# 展頻時脈（SSC）與 PK / QP / AV 偵測器

## 原理
展頻時脈（spread spectrum clocking, SSC）把時脈頻率在一個小範圍內調變，例如 0.5% down-spread。能量被分散到較寬的頻帶，在固定 RBW 下量到的峰值會下降。第 n 次諧波的展頻寬度約為 n × f0 × 展頻比例，所以高次諧波被攤得更寬、降得更多。

EN: Spread spectrum clocking (SSC) modulates the clock frequency over a small range, e.g. 0.5% down-spread, spreading the energy over a wider band so the peak measured at a fixed RBW drops; the n-th harmonic is spread by about n × f0 × the spread ratio, so higher harmonics are spread wider and drop more.

## 對偵測器的影響
- PK（peak）偵測器反應最快，SSC 降低幅度最小。
- QP（quasi-peak）與 AV（average）偵測器對調變訊號讀值較低，常比 PK 低 2–10 dB。
- 因此常見「PK 預掃超過 QP 限值，但 QP 最終量測通過」。此時判定應為需要 QP 複測（NEEDS_QP），不能直接判 FAIL。

EN: The PK detector reacts fastest and is reduced least by SSC; QP and AV detectors read a modulated signal lower, often 2–10 dB below PK; so a PK prescan over the QP limit with a passing QP final measurement is common, and the verdict should then be NEEDS_QP, not FAIL.

## 注意事項
- SSC 會影響時序與 PCIe、USB 等介面的抖動（jitter）預算，需與硬體與韌體確認允許的展頻量。
- 諧波推測時，SSC 時脈的頻率容差要加上展頻寬度，否則會漏掉候選。
- SSC 只降低量測值，不減少總輻射能量；對窄頻接收機干擾（例如無線模組靈敏度）幫助有限。

EN: SSC affects the timing and jitter budget of interfaces such as PCIe and USB, so confirm the allowed spread with hardware and firmware; when matching harmonics, widen the frequency tolerance of an SSC clock by the spread width or candidates will be missed; SSC lowers the measured value but not the total radiated energy, so it helps little against interference with narrowband receivers such as radio module sensitivity.
