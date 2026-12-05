# 屏蔽與接地（shielding and grounding）

## 開孔與縫隙
機殼開孔的屏蔽效果主要由最長尺寸決定。長條散熱槽（slot）在其長度約為半波長時會成為槽孔天線（slot antenna）。例如 1 GHz 以上的 DDR 或高速介面諧波，長槽很容易洩漏。改成多個小圓孔（蜂巢孔，honeycomb）或縮短槽長可改善。

EN: The shielding of an enclosure opening is set mainly by its longest dimension; a long ventilation slot becomes a slot antenna when its length is about half a wavelength, so harmonics above 1 GHz from DDR or fast interfaces leak easily; many small round holes (honeycomb) or shorter slots help.

## 接地與搭接
- 金屬件之間要多點、低阻抗搭接，間距小於欲抑制頻率的 1/20 波長較理想。
- 浮接的散熱片（floating heatsink）會被晶片雜訊電容耦合，像貼片天線（patch antenna）一樣輻射；用彈片多點接地。
- 機殼縫隙加導電泡棉或導電襯墊（conductive gasket），特別是後側 I/O 擋板。

EN: Bond metal parts at many low-impedance points, ideally spaced less than 1/20 wavelength of the frequency to suppress; a floating heatsink is capacitively coupled to chip noise and radiates like a patch antenna, so ground it at several points with spring contacts; fill enclosure seams with conductive foam or conductive gaskets, especially at the rear I/O shield.

## 屏蔽罩（shield can）
記憶體、射頻或高速 SoC 區可加板上屏蔽罩，接地點要足夠密，否則屏蔽罩本身會共振。

EN: Board-level shield cans can cover memory, RF or fast SoC areas; their ground points must be dense enough or the can itself resonates.

## 驗證技巧
用銅箔或導電膠帶暫時封住可疑縫隙，看讀值變化，確認後再改機構。

EN: Temporarily seal a suspect seam with copper foil or conductive tape and watch the reading before changing the mechanics.
