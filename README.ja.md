# wave-circuit-fpga: 部品を波でつなぐ実時間の回路エミュレータ

[![ci](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml/badge.svg)](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml)

[English](README.md) | [日本語](README.ja.md)

![wave-circuit-fpga: 回路の部品 1 つ 1 つを FPGA の上の小さなシミュレータにし、部品とネットが波をやり取りする](docs/images/social-preview.ja.png)

## 要旨

回路図の部品 1 つ 1 つを小さな計算の単位にして、FPGA の上で電子回路を実時間に動かす方式を確かめている。
部品とネット (接続点) は、自分につながる線の「波」(電圧と電流を 1 つにまとめた数) だけをやり取りし、回路全体の方程式 (行列) はどこにも持たない。

Python の参照モデルを 11 の回路で LTspice と比べると、すべてが同じ答えに向かい、
7 回路は 48 kHz・1 サンプル 32 tick (tick は全部の部品とネットが 1 回ずつ計算する単位) で、差が振れ幅の 1% 未満だった。
FPGA (Tang Nano 20K) では、線形の 7 回路とダイオードの 4 回路が、整数の参照モデルと 1 ビットも違わなかった。
このうちゲルマラジオのほかは、48 kHz の実時間で動いた。
トランジスタの回路の Verilog はまだ無く、中波 AM ラジオのような高周波の回路は実時間に速さが足りない。

数値は 2026-12-23 の時点のものである。動かし方は[付録 A](#付録-a-再現の方法) にある。

## 1. はじめに

### 1.1 目的

目標は、アナログ回路の回路図から Verilog のソースを自動で作り、FPGA の上で実時間にエミュレーションすることである。
回路図を書き換えると、その回路がそのまま実時間で動く装置を目指す。対象は音声帯域の回路である。

位置づけはアルゴリズムの実証 (PoC) で、実用上の意味はあまりない。あるとすれば教育の用途である。

### 1.2 いまある物と、まだ無い物

```mermaid
---
title: 図1 回路図から実機までの流れ。点線はまだ無い
---
%%{init: {"themeVariables": {"fontSize": "18px"}, "flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph PC["PC で行うこと"]
        S["アナログ回路の回路図"] -.->|読む| N["ネットリスト<br>(部品の種類・値・つなぎ方)"]
        N -->|自動で作る| V["Verilog のソース<br>(部品とネットを 1 つずつ<br>計算の回路にする)"]
        V -->|合成する| W["書き込むデータ"]
    end
    REF["Python の参照モデル"] -->|同じ計算を写す| V
    W -->|書き込む| P
    subgraph BOARD["FPGA (Tang Nano 20K)"]
        P["部品とネットが<br>波をやり取りして<br>1 サンプルずつ計算する"]
    end
    IN["音声の入力"] -.-> P
    P -.-> OUT["音声の出力"]
    classDef todo stroke-dasharray: 5 5
    class S,IN,OUT todo
```

PC の上では、部品とネットの表 (ネットリスト) から Verilog のソースを自動で作る。
ネットリストはいま Python で書いていて、回路図からの変換は無い。
Verilog にできる部品は 2 ピンの物 (電圧源・抵抗・コンデンサ・コイル・ダイオード) で、トランジスタはまだできない。
FPGA の音声の入出力も無く、入力は FPGA の中で作り、出力は JTAG で読む。

### 1.3 関連する方式

波と台形則は、波動デジタルフィルタ (WDF) と同じ物を使う。
教科書の WDF は回路をアダプタの木に組み直して反復せずに計算するが、本方式は回路図のつなぎ方のまま置き、反復して波を落ち着かせる。
考え方が最も近いのは Scattering Iterative Method (SIM) で、SIM が回路全体の散乱行列を使うのに対し、本方式はネットごとの接続点しか持たない
(SIM の中身は後の論文の再記述 [1] で確かめた。原論文は読めていない)。
反復の考え方は多次元 WDF の反復 [2] に、構造は伝送線路法 (TLM) による回路の計算 [3] に近い。
FPGA の上の WDF のエミュレータには木構造の物がある [4]。FPGA に載せた SIM は、調べた範囲では見つからなかった。

このリポジトリで「WDF」と書くときは、教科書の WDF ではなく、この変種を指す。
比べた内容は [docs/03-SIMなど先行研究との関係.md](docs/03-SIMなど先行研究との関係.md) にある。

## 2. 方法

### 2.1 回路を部品とネットに分ける

抵抗 2 本の分圧回路を例にする。

![図2 例の回路 (抵抗 2 本の分圧)](docs/out/circuit/00-READMEの図-1.svg)

この回路を、**部品** (四角) と**ネット** (丸、部品どうしの接続点) に分ける。部品とネットは線で結び、線の上を波が行き来する。

```mermaid
---
title: 図3 例の回路を部品とネットに分けた形
---
flowchart TB
    Vs["部品<br>Vs + Rs"] <-->|波| n1(("ネット<br>n1"))
    n1 <-->|波| R0["部品<br>R0"]
    R0 <-->|波| n2(("ネット<br>n2"))
    n2 <-->|波| RL["部品<br>RL"]
```

Vs と RL の残りのピンは、電圧が 0 V に固定されたネットであるグラウンドにつながる (図では省いた)。

### 2.2 tick を繰り返して波を落ち着かせる

部品もネットも、自分につながる線に届いた波だけを見て、返す波を計算する。隣より先は見ない。
**1 tick** で全部の部品が 1 回、続けて全部のネットが 1 回計算する。
部品どうし、ネットどうしは互いに依らないので、FPGA では同時に計算できる。

tick を数回から数十回繰り返すと波が落ち着き、落ち着いた波はキルヒホッフの法則と各部品の式を同時に満たす。
そこでコンデンサとコイルが状態を 1 つ進める。ここまでが **1 サンプル**で、48 kHz なら 20.8 µs に当たる。

例の回路では、10 tick で 6 桁まで正しい値になる。式と手計算の例は [docs/04-計算方法.md](docs/04-計算方法.md) にある。

![図4 10 tick で分圧の正しい値に落ち着く](docs/out/graph/00-READMEの図-1.svg)

### 2.3 コンデンサとコイルは台形則で進める

コンデンサの電圧は、流れ込んだ電流を時間で積分した値である (`i = C·dv/dt`)。
デジタルの計算では時間を 1 サンプル (`Δt`) ずつ進めるので、1 サンプルの間の積分は近似で求める。
**台形則**は、サンプルの始めと終わりの電流を直線で結び、その下の台形の面積を積分の値とする近似である。

```text
v[n] = v[n−1] + (Δt / 2C)·(i[n−1] + i[n])
     = s + R·i[n]        R = Δt / 2C、 s = v[n−1] + R·i[n−1]
```

`s` は前のサンプルで決まった値 (状態) なので、1 サンプルの間のコンデンサは「電圧源 `s` と抵抗 `R` の直列」として扱える。
コイル (`v = L·di/dt`) も同じ形になり、抵抗は `R = 2L / Δt` である。
たとえば 100 nF のコンデンサは、48 kHz (`Δt` = 20.8 µs) では `R` = 104 Ω の抵抗に見える。

こうすると、tick を繰り返す間の抵抗・コンデンサ・コイル・電源は「電圧源と抵抗」になり、計算が足し算と掛け算だけで済む。
波が落ち着いたら、その `v` と `i` から次の状態 `s ← v + R·i` を作る。

台形則は SPICE でも標準の方法で、刻みの粗さによらず安定である。誤差は `Δt` を半分にすると約 1/4 に減る。
引き換えに、サンプル周波数に近い高い周波数ほど振動がわずかに遅くなる (48 kHz で 1.6 kHz の振動なら、周波数が 0.36% 下がる)。

### 2.4 固定小数点のモデルと Verilog

参照モデルは 2 つある。倍精度の浮動小数点のモデルと、FPGA と同じ固定小数点で計算する整数のモデルである。
整数のモデルの波は符号つき 24 ビット (1 V = 2²⁰、±8 V まで) である。
抵抗・コンデンサ・コイル・電源の計算は足し算・引き算と 2 ビットのシフト、ネットの計算は線 1 本につき定数の掛け算 1 回で済む。
ダイオードは表を引いて間を直線で補い、トランジスタは 1 tick の中でニュートン法を最大 16 回回す。

Verilog は整数のモデルを写して作る。コンデンサとコイルの状態のレジスタは、波より 2 ビット広い 26 ビットにした。
1 tick は 1 クロック (ダイオードのある回路は、表を読む分を足して 2 クロック) で、サンプルの終わりの 1 クロックで状態をしまう。

### 2.5 確かめ方は 3 段

表1 確かめ方の 3 段

| 段 | 比べる物 | 合格の条件 |
| --- | --- | --- |
| 1 | LTspice と浮動小数点のモデル | 許容値の内側 (回路ごとに 1〜30 mV、中波 AM ラジオは 80 mV) |
| 2 | 浮動小数点のモデルと整数のモデル | 許容値の内側 |
| 3 | 整数のモデルと Verilog (シミュレータと実機) | 1 ビットも違わないこと |

このほか、波を使わずに回路全体の方程式を解く参照の計算 (SPICE と同じ解き方) を、答え合わせにだけ使う。
LTspice との比べは過渡解析だけにする。この方式でできるのが過渡解析だけのためである。
実機の試験は、わざと壊した回路が不合格になることも確かめる。

## 3. 結果

### 3.1 11 の回路のすべてが LTspice と同じ答えに向かう

下はダイオード検波回路 (入力は 1 kHz・振幅 2 V の正弦波) の例で、出力の差は最大 9.5 mV だった。

![図5 ダイオード検波回路](docs/out/circuit/00-READMEの図-2.svg)

![図6 検波回路の出力 (out) は LTspice と最大 9.5 mV の差で重なる](docs/out/graph/00-READMEの図-2.svg)

試した 11 の回路 (受動回路・ダイオード・トランジスタ 2SC1815) は、すべて LTspice と同じ答えに向かった (倍電圧整流回路は 64 tick のとき)。
同じ台形則で解く参照の計算は、刻みを半分にするたびに LTspice との差が約 1/4 になる。
したがって残る差は、48 kHz の刻みの粗さによる。
実時間で使えるかの判定は表2 のとおりである ([メモ 02](docs/02-WDFとSPICEのシミュレーション結果.md))。

表2 48 kHz・32 tick での LTspice との差

| 判定 | 回路 | 差の最大 (振れ幅に対して) |
| --- | --- | --- |
| 1% 未満 (7 回路) | ブリッジ、振動するブリッジ、ダイオード検波、RC はしご (3 段)、抵抗の鎖 (4 本)、ダイオードクリッパ、エミッタ接地増幅 | 0.06〜0.86% |
| tick かサンプル周波数を 2 倍にすると収まる (3 回路) | LC ローパス (5 次)、ツイン T ノッチ、倍電圧整流 | 順に 2.3%、3.5%、1.2% |
| 実時間では回せない (1 回路) | 中波 AM ラジオ (20 MHz・64 tick で計算) | 5.4% |

### 3.2 線形の回路は必ず収束し、tick の数は回路の形で決まる

線形の回路 (電圧源・R・C・L) は、線の抵抗が正ならどんな値でも収束する。
部品は波の電力を増やさず、ネットは電力を保つためである (証明の筋を書き、6 回路の数値で確かめた)。
ダイオードも同じ論法が通る (厳密な証明は書いていない)。トランジスタは増幅するので保証が無い。
正帰還の 3 回路 (シュミットトリガ・無安定マルチバイブレータ・コルピッツ発振) は発散せず、tick を増やすと LTspice の答えに近づいた
([メモ 07](docs/07-収束の理論と正帰還の回路と線の抵抗.md))。

必要な tick の数は、部品の数より回路の形で決まる。
ブリッジ回路は 10〜20 tick で足りるが、直列につなぐ形は遅い。
折れ点 1 kHz の直列のコンデンサは、24 ビットの精度まで落ち着くのに 1 個で 131 tick、2 個で 471 tick かかった ([メモ 13](docs/13-部品1個から中波ラジオまでのテストの方針.md))。

tick を減らす手は 2 つ試した。どちらも浮動小数点のモデルだけの結果で、Verilog には入れていない。
輪の無い回路は、線の抵抗を回路の形から決めると大きく減り、抵抗 64 本の鎖は 13874 tick が 65 tick になった ([メモ 07](docs/07-収束の理論と正帰還の回路と線の抵抗.md))。
部品が自分の情報だけで決める係数では、8 回路のうち 3 回路で減った ([メモ 11](docs/11-部品ごとの計算方法でtickを減らす.md))。

### 3.3 整数の計算は浮動小数点の計算に近い

線形の部品は、語長 24 ビット・係数 18 ビット・16 tick で SN 比 91〜102 dB だった (`experiments.fixed_point`)。
ダイオードの表 (15.6 mV 刻み) を使う整数のモデルは、tick が足りている 8 回路で、浮動小数点のモデルとの差が 0.073 mV 以下だった。
倍電圧整流回路は 1.05 mV ずれた。原因はネットの係数の語の幅にある。
トランジスタは、ニュートン法を 16 回まで回すと、参照の計算との差がエミッタフォロワで 3 µV、エミッタ接地で 0.2 mV まで下がった。
1 tick に 1 回だけでは、無安定マルチバイブレータが発振しない ([メモ 13](docs/13-部品1個から中波ラジオまでのテストの方針.md))。

### 3.4 実機の 11 回路は整数のモデルと 1 ビットも違わない

ネットリストから作った Verilog は、シミュレータ (iverilog) でも実機 (Tang Nano 20K) でも、整数のモデルと一致した。
回路の組は 3.1 の 11 回路と一部が違う。実機の組には抵抗 2 本などの小さな回路とゲルマラジオが入り、トランジスタの回路は入らない。
実機では tick を 32 にして、出力 48,000 個 (1 秒ぶん) の CRC と、先頭の 1024 個を 1 個ずつ比べた (ゲルマラジオの CRC は 20,000 個)。

表3 実機で合格した回路 ([メモ 12](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md))

| 回路 | 数 | 動かし方 | クロック / サンプル | LUT4 | MULT18X18 |
| --- | --- | --- | --- | --- | --- |
| 線形 (抵抗の直列と並列、C の直列、L の直列、ブリッジ、5 次の LC ローパス、ツイン T) | 7 | 48 kHz の実時間 | 34 | 1864〜3702 | 3〜12 |
| ダイオード (検波、クリッパ、倍電圧整流) | 3 | 48 kHz の実時間 | 66 | 2325〜2969 | 6〜10 |
| ゲルマラジオ | 1 | 375 kHz (実時間の 1/53) | 66 | 3119 | 9 |

LUT4 と MULT18X18 は、計測の回路と JTAG の口を含む nextpnr の報告である (チップの全体は LUT4 が 20736 個、MULT18X18 が 48 個)。
クロックは 27 MHz なので、48 kHz の 1 サンプルには 562〜563 クロックある。
ゲルマラジオは回路の刻みが 20 MHz のため、ゆっくり回して答えだけを比べた。

試験が誤りを見つけられることも確かめた。
ネットの係数、tick の数、サンプルの合図の分周、ダイオードの表をわざと壊した回路は、どれも不合格になった。

## 4. 考察

### 4.1 音声の回路は速さに余裕があり、先に尽きるのは掛け算器

音声の回路に要る速さは 48 kHz × 32 tick = 毎秒 1.54 M tick である。
表3 のとおり、線形の回路は 1 サンプルの 562 クロックのうち 34 クロック (約 6%)、ダイオードの回路は 66 クロック (約 12%) で計算が終わる。

回路の大きさのほうは、掛け算器で頭を打つ。
部品とネットを全部並べる今の作りで置けるのは、グラウンドでないピンで 24 本ほどである。
エミッタ接地増幅回路 (16 本) は収まるが、中波 AM ラジオ (45 本) は収まらない。
ダイオードとトランジスタの中の掛け算は、この数に入っていない ([メモ 04](docs/04-計算方法.md))。

### 4.2 向くのは音声帯域の回路を載せ替える装置

向くのは、音声帯域のアナログ回路 (エフェクタ・アンプ・フィルタ) を、回路図のつなぎ方のまま動かす用途である。
部品の値を変える、部品を壊す、回路をつなぎ替えるといったことが、回路の書き換えで試せる。
エフェクタを 1 台作るだけなら実物の回路か DSP で足りるので、この方式が生きるのは、いろいろな回路を載せ替える汎用の装置 (教育・試作) である。

高周波の回路には向かない。
中波 AM ラジオは計算は正しいが、実時間には毎秒 1.28 G tick が要り、455 kHz の IF から後ろだけに絞っても毎秒 320 M tick が要る
([メモ 08](docs/08-IFから後ろだけをFPGAで回す案の検討.md))。
電波を受けて復調することが目的なら、普通の SDR のほうが軽く、性能も良い ([メモ 09](docs/09-普通のSDRと比べたWDFの長所と短所.md))。

### 4.3 実機の合格が示すのは、整数のモデルと同じ計算まで

tick が足りず波が落ち着いていない出力も、同じ tick の数で回した整数のモデルとは一致する。
実際にダイオード検波は、tick を増やすと出力が少し変わり、32 tick では落ち着ききっていない ([メモ 12](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md))。
回路として正しいかは段 1 と段 2 で見るので、tick の数は Python の側で先に決める。

## 5. 限界と残る課題

- トランジスタの Verilog と実機。整数のモデルまでは出来ているが、1 tick に最大 16 回のニュートン法を FPGA でどう回すかは決めていない
- 回路図 (tommie-fence の YAML) からネットリストへの変換
- ボードの外との入出力 (DAC や音声)
- 語の幅。波は ±8 V までで、9 V の電源を使うトランジスタの回路はそのままでは入らない
- トランジスタを含む回路の収束の保証
- 輪のある回路で、線の抵抗を回路の形から決める方法
- トランジスタの容量と走行時間。入れていないので高周波では実物と合わない
- 実機で確かめたクロックは 27 MHz まで
- FPGA の速さと資源の数字は、実機で回した回路のほかは見積もりである

## 6. 結論

行列を持たず、部品とネットが波をやり取りする方式は、試した 11 の回路で LTspice と同じ答えに向かった。
2 ピンの部品の回路は、FPGA の上でも整数のモデルと 1 ビットも違わず動き、音声帯域では速さに余裕がある。

回路図を書き換えるとそのまま実時間で動く、という目標に足りないのは、トランジスタの Verilog、回路図からネットリストへの変換、音声の入出力である。
回路を大きくするには、掛け算器の使い方も変える必要がある。

## 参考文献

1. Proverbio・Bernardini・Sarti、EUSIPCO 2020 ([PDF](https://www.eurasip.org/Proceedings/Eusipco/Eusipco2020/pdfs/0000151.pdf)) — SIM の再記述と、散乱行列の更新を減らす工夫
2. Schwerdtfeger・Kummert、EUSIPCO 2014 ([PDF](https://new.eurasip.org/Proceedings/Eusipco/Eusipco2014/HTML/papers/1569923213.pdf)) — 多次元 WDF による反復
3. Hui・Christopoulos、Proc. IEE A 139 巻 6 号、1992 年 ([抄録](https://repository.hku.hk/handle/10722/136928)) — TLM による回路シミュレーション
4. Alshaya ら、ISCAS 2016 ([抄録](https://ieeexplore.ieee.org/document/7527483)) — FPGA の WDF エミュレータ

## 付録 A. 再現の方法

Python 3.11 以上が要る。LTspice は要らない (比べる相手の波形を `data/ltspice/` に入れてある)。

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pytest pytest-xdist
.venv/bin/python -m pytest -n auto --dist worksteal  # 全部のテスト。4 コアで約 1 分
.venv/bin/python -m experiments.compare_ltspice      # LTspice との比較 (表2 の元の数)
```

Verilog のテストには iverilog が要る (無ければ飛ばす)。
実機の試験には Tang Nano 20K と OSS CAD Suite、それに JTAG の口とビルドの道具がある
[tommie-circuit-workbook](https://github.com/tommie-jp/tommie-circuit-workbook) の作業ツリーが要る。

```bash
export TOMMIE_CIRCUIT_WORKBOOK=<tommie-circuit-workbook の作業ツリー>
.venv/bin/python -m hwtest.run bridge                # 実機。合格なら終了コード 0
.venv/bin/python -m hwtest.run bridge --broken coef  # わざと壊した回路。不合格 (1) になる
.venv/bin/python -m hwtest.run bridge --sim          # ボード無し (シミュレーション)
```

メモの表の数字は、`experiments/` のスクリプトで出し直せる。

| コマンド (`.venv/bin/python -m` に続けて) | 出すもの |
| --- | --- |
| `experiments.compare_ltspice` | 回路ごとの LTspice との差 |
| `experiments.finer_steps` | 刻みを細かくしたときの LTspice との差 |
| `experiments.tick_count` | 回路ごとの必要な tick の数 |
| `experiments.fixed_point` | 固定小数点の精度 |
| `experiments.fixed_transistor` | 整数のトランジスタの精度 (約 3 分) |
| `experiments.convergence_theory` | 収束の理論の数値での確認 |
| `experiments.link_resistance` | 線の抵抗の決め方と tick の数 |
| `experiments.part_rules` | 部品ごとの係数と tick の数 (約 15 分) |
| `experiments.feedback_circuits` | 正帰還の 3 回路 (約 10 分) |
| `experiments.if_stage`・`experiments.if_50khz` | 中波 AM ラジオの IF から後ろ (それぞれ約 2 分半) |
| `experiments.rtl_resources` | Verilog の資源と最高周波数 (OSS CAD Suite が要る) |

`docs/` の回路図とグラフを描き直すには Node.js 22 以上が要る。

```bash
npm install                            # 図を描く道具 (tommie-fence) を入れる。最初の 1 回
.venv/bin/python -m scripts.figures    # docs/ のフェンスを SVG に描き直す
```

## 付録 B. 構成

| パス | 役割 |
| --- | --- |
| `wavesim/` | 参照モデル。`float_sim.py` (浮動小数点)、`fixed_sim.py` (ビット精度の整数)、`reference.py` (答え合わせ用の SPICE 流の計算)、`verilog.py` (ネットリストから Verilog を作る) |
| `rtl/` | 部品とネットの Verilog と、実機の計測の回路 |
| `hwtest/` | 実機とシミュレーションの試験。期待値と合否を出す |
| `tests/` | メモの数字を再現するテストと、Verilog のテスト |
| `experiments/` | メモの表を出力するスクリプト |
| `spice/` | LTspice に与えたネットリスト |
| `data/ltspice/` | LTspice が出した波形 (CSV) |
| `docs/` | 検討メモ (英語版は `*.en.md`)。`docs/out/` は図の SVG |
| `scripts/figures.py` | `docs/` の回路図とグラフを SVG に描く |

## 付録 C. 図の描き方

この README と `docs/` のメモの回路図とグラフは、[tommie-fence](https://github.com/tommie-jp/tommie-fence) で描いている。
回路図は [circuit-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/circuit-fence)、グラフは [graph-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/graph-fence) である。
どちらも Markdown の中に YAML のフェンス (` ```circuit `・` ```graph `) として書き、部品・つなぎ方・データを文字で持つ。
構成や順番の図は、PlantUML のフェンス (` ```plantuml `) で描く。

GitHub はフェンスを図にしないので、`scripts/figures.py` がフェンスを SVG (`docs/out/`) に描き、フェンスの直後にその画像の行を置く。
フェンスの 1 行目のコメント (`# 回路図 (tommie-fence の circuit フェンス)` など) は、何の図かを示す名札である。
画像の行と名札はスクリプトが書くので、図を直すときはフェンスだけを直して `scripts.figures` を回す。
VS Code に tommie-fence の拡張 ([Releases](https://github.com/tommie-jp/tommie-fence/releases) の `.vsix`) を入れると、Markdown のプレビューでフェンスがそのまま図になる。
何も入れずに試すなら、ブラウザで動く [playground](https://tommie-jp.github.io/tommie-fence/) がある。

## 付録 D. 検討メモ

メモは日本語で、どれも結論から書いてある。右の列は英語版 (訳) へのリンクである。

| メモ | 内容 | 英語版 |
| --- | --- | --- |
| [01 検証に使った回路](docs/01-検証に使った回路.md) | 答え合わせに使った回路の図と入力 | [English](docs/01-test-circuits.en.md) |
| [02 WDF と SPICE のシミュレーション結果](docs/02-WDFとSPICEのシミュレーション結果.md) | 11 の回路の波形を LTspice と重ねた記録 | [English](docs/02-wdf-vs-spice-results.en.md) |
| [03 SIM など先行研究との関係](docs/03-SIMなど先行研究との関係.md) | 既存の方式 (SIM・WDF・TLM) との違い | [English](docs/03-relation-to-sim-and-prior-work.en.md) |
| [04 計算方法](docs/04-計算方法.md) | 式、手計算の例、長所と短所 | [English](docs/04-how-the-computation-works.en.md) |
| [05 LTspice の計算方法を FPGA で実時間に回せるか](docs/05-LTspiceの計算方法をFPGAで実時間に回せるか.md) | SPICE をそのまま FPGA に載せる場合との比較 | [English](docs/05-ltspice-algorithm-on-an-fpga.en.md) |
| [06 波の方式の懸念と改善案](docs/06-波の方式の懸念と改善案.md) | 弱点と、次に確かめること | [English](docs/06-concerns-and-improvements.en.md) |
| [07 収束の理論と正帰還の回路と線の抵抗](docs/07-収束の理論と正帰還の回路と線の抵抗.md) | 収束の証明の筋、正帰還の 3 回路、線の抵抗の決め方 | [English](docs/07-convergence-feedback-and-line-resistance.en.md) |
| [08 IF から後ろだけを FPGA で回す案の検討](docs/08-IFから後ろだけをFPGAで回す案の検討.md) | 中波 AM ラジオの後半だけを載せる場合の速さ | [English](docs/08-only-the-stages-after-the-if-on-an-fpga.en.md) |
| [09 普通の SDR と比べた WDF の長所と短所](docs/09-普通のSDRと比べたWDFの長所と短所.md) | この方式を何に使うのが筋か | [English](docs/09-strengths-and-weaknesses-vs-sdr.en.md) |
| [10 回路を書き換えられる FPGA の作り方の検討](docs/10-回路を書き換えられるFPGAの作り方の検討.md) | 合成し直さずに回路を書き換える作り方の比較 | [English](docs/10-fpga-with-rewritable-circuits.en.md) |
| [11 部品ごとの計算方法で tick を減らす](docs/11-部品ごとの計算方法でtickを減らす.md) | 部品が自分の情報だけで決める係数と、8 回路での tick 数 | [English](docs/11-fewer-ticks-with-per-part-rules.en.md) |
| [12 実機のリアルタイム動作を JTAG で確かめる方法](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md) | 外に回路をつながずに、実時間で動いていることを JTAG で確かめる方法と、自動テスト (線形とダイオードの回路は実機で確認) | [English](docs/12-checking-real-time-operation-over-jtag.en.md) |
| [13 部品 1 個から中波ラジオまでのテストの方針](docs/13-部品1個から中波ラジオまでのテストの方針.md) | 部品 1 個の仮想 VNA テストから段を踏む順番と、LTspice・モデル・FPGA の比べ方 (線形とダイオードの回路は FPGA で突き合わせた) | [English](docs/13-test-plan-from-single-parts-to-the-am-radio.en.md) |
| [14 音を USB で通して回路を耳と数値で確かめる](docs/14-USBで音を通して回路を確かめる.md) | PC の音を FPGA の回路に通して鳴らす方法と、7 回路の実機の突き合わせ・周波数特性・波形 | — |
| [16 標準電波 JJY を受けて時刻を UART に出す構想](docs/16-標準電波JJYを受けて時刻をUARTに出す構想.md) | 40 kHz の標準電波をダイオード検波の回路で受けて時刻を読む案。計算とシミュレーションだけで、まだ作っていない | [English](docs/16-receiving-jjy-time-over-uart.en.md) |

## ライセンス

MIT ([LICENSE](LICENSE))

LTspice は Analog Devices, Inc. の商標です。Tang Nano は Sipeed の製品です。
