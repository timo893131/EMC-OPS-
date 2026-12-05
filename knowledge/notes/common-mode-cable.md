# 共模雜訊與纜線輻射（common-mode current on cables）

## 現象
30–300 MHz 的輻射峰對纜線擺放非常敏感：移動 USB、LAN、電源線，讀值變化數 dB。通常是纜線上的共模電流（common-mode current）在輻射，纜線本身成為天線。

EN: Radiated peaks at 30–300 MHz that are very sensitive to cable placement (moving USB, LAN or power cables changes the reading by several dB) usually come from common-mode current on the cable, which acts as the antenna.

## 判斷方法
- 用電流探棒（current clamp）量纜線共模電流，與輻射讀值趨勢比對。
- 拔掉或更換纜線、在纜線上套鐵氧體夾（clamp-on ferrite）看變化。
- 檢查連接器外殼與機殼的接觸，360 度搭接（360-degree shield termination）比 pigtail 好很多。

EN: Measure the cable common-mode current with a current clamp and compare its trend with the radiated reading; unplug or swap the cable, or add a clamp-on ferrite, and watch the change; check the contact between connector shell and chassis: a 360-degree shield termination is much better than a pigtail.

## 對策
- 連接器端加共模扼流圈（common-mode choke），例如 USB、Ethernet 中心抽頭。
- Ethernet 的 Bob-Smith 終端與變壓器中心抽頭接法要正確。
- 纜線屏蔽在入口處直接接到機殼地（chassis ground），避免屏蔽電流流進板子。
- 系統端加纜線鐵氧體可作為快速驗證，但量產通常改板或改連接器。

EN: Add a common-mode choke at the connector (e.g. USB, Ethernet center taps); terminate Ethernet center taps correctly (Bob-Smith termination, transformer center tap); bond the cable shield to chassis ground at the entry so shield current does not flow into the board; a cable ferrite at the system end is a quick check, but production usually changes the board or connector.

## USB3 與 2.4 GHz
USB3 SuperSpeed 訊號與其展頻會在 2.4 GHz 附近產生寬帶雜訊，也可能干擾 Wi‑Fi／Bluetooth。若接上 USB3 隨身碟才超標，優先檢查 USB3 receptacle 的外殼接地與 EMI 彈片（EMI fingers）。

EN: USB3 SuperSpeed signalling and its spread spectrum create broadband noise near 2.4 GHz and can interfere with Wi-Fi and Bluetooth. If the failure appears only with a USB3 storage device attached, first check the grounding of the USB3 receptacle shell and its EMI fingers.
