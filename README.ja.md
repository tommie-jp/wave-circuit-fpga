# wave-circuit-fpga

[![ci](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml/badge.svg)](https://github.com/tommie-jp/wave-circuit-fpga/actions/workflows/ci.yml)

[English](README.md) | [日本語](README.ja.md)

![wave-circuit-fpga: 回路の部品 1 つ 1 つを FPGA の上の小さなシミュレータにし、部品とネットが波をやり取りする](docs/images/social-preview.ja.png)

回路図の部品 1 つ 1 つを小さな計算の単位にして、FPGA の上で電子回路を実時間に動かすための回路エミュレータです。
部品どうしは「波」(電圧と電流を 1 つにまとめた数) をやり取りするだけで、回路全体の方程式 (行列) をどこにも持ちません。

## やりたいこと

アナログ回路の回路図から Verilog のソースを自動で作り、FPGA (Tang Nano 20K) の上で実時間にエミュレーションします。
回路図を書き換えると、その回路がそのまま実時間で動く装置を目指しています。対象は音声帯域の回路です。

```mermaid
%%{init: {"themeVariables": {"fontSize": "18px"}, "flowchart": {"wrappingWidth": 320}}}%%
flowchart TB
    subgraph PC["PC で行うこと"]
        S["アナログ回路の回路図"] -->|読む| N["ネットリスト<br>(部品の種類・値・つなぎ方)"]
        N -->|自動で作る| V["Verilog のソース<br>(部品とネットを 1 つずつ<br>計算の回路にする)"]
        V -->|合成する| W["書き込むデータ"]
    end
    REF["Python の参照モデル<br>(いまある)"] -.->|計算のしかたを写す| V
    W -->|書き込む| P
    subgraph BOARD["FPGA (Tang Nano 20K)"]
        P["部品とネットが<br>波をやり取りして<br>1 サンプルずつ計算する"]
    end
    IN["音声の入力"] --> P --> OUT["音声の出力"]
    classDef todo stroke-dasharray: 5 5
    class S,N,V,W,P todo
```

- 点線の枠はまだ作っていないもの、実線の枠はいまあるものです。
- PC では、回路図から部品とネットの表 (ネットリスト) を作り、その表から Verilog のソースを自動で作ります。
- FPGA の中では、部品とネットの 1 つ 1 つが小さな計算の回路になり、全部が同時に動きます。計算のしかたは次の「しくみ」の節で説明します。
- いまあるのは、FPGA で行うのと同じ計算をする Python の参照モデルと、2 ピンの部品の回路 (電圧源・抵抗・コンデンサ・コイル・ダイオード) の Verilog です。Verilog は参照モデルを写して作ります。

> **いまの段階:** 方式を確かめるための Python の参照モデルは、おおよそ上手く動いています。
> 試した 11 の回路のすべてで LTspice と同じ答えに向かい、そのうち 7 回路は 48 kHz・32 tick で差が振れ幅の 1% 未満です
> ([確かめてあること](#確かめてあること))。
> ネットリストから Verilog を作る道具は、電圧源・抵抗・コンデンサ・コイル・ダイオードの回路まで出来ています (シミュレータと実機の Tang Nano 20K で、整数の参照モデルと 1 ビットも違わないことを確かめています。実機では 48 kHz で回し、JTAG で読みました。刻みが 20 MHz のゲルマラジオは、遅く回して答えだけを比べました。[メモ 12](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md))。トランジスタはまだありません。

## 目的

アルゴリズムの実証 (PoC) です。実用上の意味はあまりありません。
あるとすれば、教育の用途です。

## しくみ

抵抗 2 本の分圧回路を例にします。

![図1 例の回路 (抵抗 2 本の分圧)](docs/out/circuit/00-READMEの図-1.svg)

この回路を、**部品** (四角) と**ネット** (丸、部品どうしの接続点) に分けます。
部品とネットは線でつながり、線の上を波が行き来します。

```mermaid
flowchart TB
    Vs["部品<br>Vs + Rs"] <-->|波| n1(("ネット<br>n1"))
    n1 <-->|波| R0["部品<br>R0"]
    R0 <-->|波| n2(("ネット<br>n2"))
    n2 <-->|波| RL["部品<br>RL"]
```

(Vs と RL の残りのピンは、電圧が 0 V に固定されたネットであるグラウンドにつながります。図では省きました。)

- 部品もネットも、自分につながる線に届いた波だけを見て、返す波を計算します。隣より先は見ません。
- **1 tick** で、全部の部品が 1 回、続けて全部のネットが 1 回計算します。互いに依らないので、FPGA では全部を同時に計算できます。
- tick を数〜数十回繰り返すと波が落ち着きます。落ち着いた波は、キルヒホッフの法則と各部品の式を同時に満たします。
- 落ち着いたら、コンデンサとコイルが状態を 1 つ進めます。ここまでが **1 サンプル** (48 kHz なら 20.8 µs) です。

例の回路では、10 tick で 6 桁まで正しい値になります。

![図2 10 tick で分圧の正しい値に落ち着く](docs/out/graph/00-READMEの図-1.svg)

式と手計算の例は [docs/04-計算方法.md](docs/04-計算方法.md) にあります。

### コンデンサとコイルは台形則で進める

コンデンサの電圧は、流れ込んだ電流を時間で積分したものです (`i = C·dv/dt`)。
デジタルの計算では時間を 1 サンプル (`Δt`) ずつ進めるので、1 サンプルの間の積分を近似で求めます。
**台形則**は、サンプルの始めと終わりの電流を直線で結び、その下の台形の面積を積分の値とする近似です。

```text
v[n] = v[n−1] + (Δt / 2C)·(i[n−1] + i[n])
     = s + R·i[n]        R = Δt / 2C、 s = v[n−1] + R·i[n−1]
```

`s` は前のサンプルで決まった値 (状態) です。つまり 1 サンプルの間、コンデンサは「電圧源 `s` と抵抗 `R` の直列」として扱えます。
コイル (`v = L·di/dt`) も同じ形になり、抵抗は `R = 2L / Δt` です。
たとえば 100 nF のコンデンサは、48 kHz (`Δt` = 20.8 µs) では `R` = 104 Ω の抵抗に見えます。

- こうすると、tick を繰り返す間はどの部品も「電圧源と抵抗」になり、計算が足し算と掛け算だけで済みます。
- 波が落ち着いたら、その `v` と `i` から次の状態 `s ← v + R·i` を作ります。これが「状態を 1 つ進める」の中身です。
- 台形則は SPICE でも標準的に使われる方法で、刻みの粗さによらず安定です。誤差は `Δt` を半分にすると約 1/4 に減ります。
- 引き換えに、サンプル周波数に近い高い周波数ほど振動がわずかに遅くなります (48 kHz で 1.6 kHz の振動なら、周波数が 0.36% 下がります)。

この方式は波動デジタルフィルタ (WDF) と同じ波と台形則を使いますが、教科書の WDF と違い、回路を木に組み直さず、反復して落ち着かせます。
メモの中で「WDF」と書いているのは、この変種のことです (既存の方式との関係は [docs/03-SIMなど先行研究との関係.md](docs/03-SIMなど先行研究との関係.md))。

## 確かめてあること

参照モデルの波形を、同じ回路の LTspice の波形と比べています。下はダイオード検波回路 (入力は 1 kHz・振幅 2 V の正弦波) の例です。

![図3 ダイオード検波回路](docs/out/circuit/00-READMEの図-2.svg)

![図4 検波回路の出力 (out) は LTspice と最大 9.5 mV の差で重なる](docs/out/graph/00-READMEの図-2.svg)

| 確かめたこと | 結果 | メモ |
| --- | --- | --- |
| LTspice と同じ答えになるか | 試した 11 の回路 (受動回路・ダイオード・トランジスタ 2SC1815) のすべてで、同じ答えに向かう。差は 48 kHz の刻みの粗さから来る | [02](docs/02-WDFとSPICEのシミュレーション結果.md) |
| 音声帯域で実用になるか | 48 kHz・32 tick で、7 回路は LTspice との差が振れ幅の 1% 未満。3 回路は tick の数かサンプル周波数を 2 倍にすると収まる | [02](docs/02-WDFとSPICEのシミュレーション結果.md) |
| 必ず収束するか | 線形の回路 (電圧源・R・C・L) は必ず収束する (証明の筋と、6 回路の数値)。ダイオードも同じ論法が通る。トランジスタは保証が無い | [07](docs/07-収束の理論と正帰還の回路と線の抵抗.md) |
| 正帰還の回路で暴走しないか | シュミットトリガ・無安定マルチバイブレータ・コルピッツ発振の 3 回路は、発散せず LTspice の答えに近づいた | [07](docs/07-収束の理論と正帰還の回路と線の抵抗.md) |
| tick は何回要るか | 部品の数ではなく回路の形で決まる。ブリッジ回路は 10〜20 tick。輪の無い回路は、線の抵抗の決め方を変えると大きく減る (抵抗 64 本の鎖で 13874 tick → 65 tick) | [04](docs/04-計算方法.md)・[07](docs/07-収束の理論と正帰還の回路と線の抵抗.md) |
| 整数で計算できるか | 語長 24 bit・係数 18 bit・16 tick で SN 比 91〜102 dB (線形の部品だけ) | `experiments.fixed_point` |
| FPGA の速さは足りるか | 音声の回路は 48 kHz × 32 tick = 毎秒 1.54 M tick。Tang Nano 20K の見積もり (毎秒 25〜75 M tick) に収まる。線形の 7 回路とダイオードの 3 回路は、実機で 48 kHz × 32 tick を確かめた | [08](docs/08-IFから後ろだけをFPGAで回す案の検討.md)・[09](docs/09-普通のSDRと比べたWDFの長所と短所.md) |

## 向いていること、向いていないこと

- **向いている:** 音声帯域のアナログ回路 (エフェクタ・アンプ・フィルタ) を、回路図のまま動かすこと。部品の値を変える、部品を壊す、回路をつなぎ替える、といったことが回路図の書き換えで試せます。
- **向いていない:** 高周波の回路。中波 AM ラジオは、計算は正しくても実時間には毎秒 1.28 G tick が要り、455 kHz の IF から後ろだけに絞っても毎秒 320 M tick が要ります。
- **向いていない:** 電波を受けて復調するのが目的の用途。それは普通の SDR のほうが軽く、性能も良いです。
- エフェクタを 1 台作るだけなら、実物の回路か DSP で足ります。この方式が生きるのは、いろいろな回路を載せ替える汎用の装置 (教育・試作) として使うときです。

## 動かし方

Python 3.11 以上が要ります。LTspice は要りません (比べる相手の波形を `data/ltspice/` に入れてあります)。

```bash
python3 -m venv .venv
.venv/bin/pip install numpy pytest
.venv/bin/python -m pytest                        # 145 件、約 105 秒
.venv/bin/python -m experiments.compare_ltspice   # LTspice との比較の表を出す
```

メモの表の数字は `experiments/` のスクリプトで出し直せます。

| コマンド (`.venv/bin/python -m` に続けて) | 出すもの |
| --- | --- |
| `experiments.compare_ltspice` | 回路ごとの LTspice との差 |
| `experiments.finer_steps` | 刻みを細かくしたときの LTspice との差 |
| `experiments.tick_count` | 回路ごとの必要な tick の数 |
| `experiments.fixed_point` | 固定小数点の精度 |
| `experiments.convergence_theory` | 収束の理論の数値での確認 |
| `experiments.link_resistance` | 線の抵抗の決め方と tick の数 |
| `experiments.feedback_circuits` | 正帰還の 3 回路 (約 10 分) |
| `experiments.if_stage`・`experiments.if_50khz` | 中波 AM ラジオの IF から後ろ (それぞれ約 2 分半) |

`docs/` の回路図とグラフを描き直すには Node.js 22 以上が要ります。

```bash
npm install                            # 図を描く道具 (tommie-fence) を入れる。最初の 1 回
.venv/bin/python -m scripts.figures    # docs/ のフェンスを SVG に描き直す
```

## 構成

| パス | 役割 |
| --- | --- |
| `wavesim/` | 参照モデル。`float_sim.py` (浮動小数点)、`fixed_sim.py` (ビット精度の整数、線形の部品だけ)、`reference.py` (答え合わせ用の SPICE 流の計算) |
| `tests/` | メモの数字を再現するテスト |
| `experiments/` | メモの表を出力するスクリプト |
| `spice/` | LTspice に与えたネットリスト |
| `data/ltspice/` | LTspice が出した波形 (CSV) |
| `docs/` | 検討メモ (英語版は `*.en.md`)。`docs/out/` は図の SVG |
| `scripts/figures.py` | `docs/` の回路図とグラフを SVG に描く |

## 図の描き方

この README と `docs/` のメモの回路図とグラフは、[tommie-fence](https://github.com/tommie-jp/tommie-fence) で描いています。
回路図は [circuit-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/circuit-fence)、グラフは [graph-fence](https://github.com/tommie-jp/tommie-fence/tree/main/packages/graph-fence) です。
どちらも Markdown の中に YAML のフェンス (` ```circuit `・` ```graph `) として書き、部品・つなぎ方・データを文字で持ちます。

GitHub はフェンスを図にしないので、`scripts/figures.py` がフェンスを SVG (`docs/out/`) に描き、フェンスの直後にその画像の行を置いています。
フェンスの 1 行目のコメント (`# 回路図 (tommie-fence の circuit フェンス)` など) は、何の図かを示す名札です。
画像の行と名札はスクリプトが書くので、図を直すときはフェンスだけを直して `scripts.figures` を回します。
VS Code に tommie-fence の拡張 ([Releases](https://github.com/tommie-jp/tommie-fence/releases) の `.vsix`) を入れると、Markdown のプレビューでフェンスがそのまま図になります。
何も入れずに試すなら、ブラウザで動く [playground](https://tommie-jp.github.io/tommie-fence/) があります。

## 検討メモ

メモは日本語です。どれも結論から書いてあります。右の列は英語版 (訳) へのリンクです。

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
| [13 部品 1 個から中波ラジオまでのテストの方針](docs/13-部品1個から中波ラジオまでのテストの方針.md) | 部品 1 個の仮想 VNA テストから段を踏む順番と、LTspice・モデル・FPGA の比べ方 (方針。FPGA では未検証) | [English](docs/13-test-plan-from-single-parts-to-the-am-radio.en.md) |

## まだ無いもの

- トランジスタの Verilog と、その実機での動作。FPGA の速さと資源の数字は、線形とダイオードの回路の合成と実機の結果 ([メモ 04](docs/04-計算方法.md)・[メモ 12](docs/12-実機のリアルタイム動作をJTAGで確かめる方法.md)) のほかは見積もりです
- トランジスタを含む回路の収束の保証
- 輪のある回路で、線の抵抗を回路の形から決める方法
- トランジスタの容量と走行時間 (高周波では実物と合いません)
- 回路図 (tommie-fence の YAML) からネットリストへの変換

## ライセンス

MIT ([LICENSE](LICENSE))

LTspice は Analog Devices, Inc. の商標です。Tang Nano は Sipeed の製品です。
