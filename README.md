*This project has been created as part of the 42 curriculum by tsito.*

<h1 align="center">Fly-in</h1>

<p align="center">
  <strong>Conflict-free route planning for a fleet of autonomous drones</strong>
  <br>
  Deliver every drone from start to goal through a capacity-constrained network in as few turns as possible.
</p>

<p align="center">
  <img alt="42 cursus" src="https://img.shields.io/badge/42-cursus-000000?logo=42&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="uv" src="https://img.shields.io/badge/package_manager-uv-DE5FE9?logo=uv&logoColor=white">
  <img alt="mypy strict" src="https://img.shields.io/badge/mypy-strict-2A6DB2">
  <img alt="flake8" src="https://img.shields.io/badge/flake8-passing-4C9A2A">
</p>

<p align="center">
  <a href="#description">Description</a> •
  <a href="#instructions">Instructions</a> •
  <a href="#example">Example</a> •
  <a href="#algorithm">Algorithm</a> •
  <a href="#visualizer">Visualizer</a> •
  <a href="#performance">Performance</a> •
  <a href="#resources">Resources</a> •
  <a href="#japanese">日本語</a>
</p>

<p align="center">
  <img src="assets/fly-in-demo.gif" alt="Fly-in visualizer replaying the maze nightmare map" width="900">
</p>

## Description

**Fly-in** is a 42 curriculum project that schedules a fleet of drones across a graph of zones and bidirectional connections. All drones start at a single `start_hub` and must reach a single `end_hub` in as few simulation turns as possible.

Drones move in parallel, subject to zone capacities, shared bidirectional link capacities, `blocked` zones, and 2-turn `restricted` zones. To handle congestion without collisions or deadlocks, the planner combines **Space-Time A*** with **cooperative reservations**—letting drones either take alternate routes or wait in place until a bottleneck clears.

The implementation is fully object-oriented and type-safe, built without external graph libraries (`networkx`, `graphlib`, etc.), and passes both `flake8` and `mypy --strict`.

## Instructions

**Prerequisites:** Python 3.10+ and [uv](https://docs.astral.sh/uv/).

```sh
make install                                  # Install dependencies
make run                                      # Run the default map (maps/easy/01_linear_path.txt)
make run MAP=maps/hard/01_maze_nightmare.txt  # Run a specific map
make gui MAP=maps/hard/01_maze_nightmare.txt  # Run with the Flet visualizer
```

You can also invoke the CLI directly (pass `-g` / `--gui` to open the visualizer alongside terminal output):

```sh
uv run fly-in maps/hard/01_maze_nightmare.txt --gui
```

| Command | Purpose |
| --- | --- |
| `make test` | Run the pytest suite (289 tests) |
| `make lint` | Run `flake8` and `mypy` |
| `make lint-strict` | Run `flake8` and `mypy --strict` |
| `make debug` | Run under Python's `pdb` debugger |
| `make clean` | Remove Python caches |

## Example

A map starts with `nb_drones`, defines every zone before any connection referencing it, and attaches optional metadata inside `[...]`. Lines starting with `#` are comments, and zone names cannot contain spaces or `-`.

**Input** (`maps/easy/01_linear_path.txt`):

```text
nb_drones: 2

start_hub: start 0 0 [color=green]
hub: waypoint1 1 0 [color=blue]
hub: waypoint2 2 0 [color=blue]
end_hub: goal 3 0 [color=red]

connection: start-waypoint1
connection: waypoint1-waypoint2
connection: waypoint2-goal
```

**Output** (`uv run fly-in maps/easy/01_linear_path.txt`):

```text
D1-waypoint1
D1-waypoint2 D2-waypoint1
D1-goal D2-waypoint2
D2-goal
```

Each line corresponds to one turn and lists only drones that moved (waiting or already-delivered drones are omitted). A drone crossing into a `restricted` zone is printed with both endpoints of the connection (`D1-origin-destination`).

### Map Elements & Zone Types

- **Zone roles:** `start_hub` (origin, unlimited capacity), `end_hub` (destination, unlimited capacity), and `hub` (intermediate zone, default capacity `1`).
- **Connections:** Bidirectional links between two zones with shared capacity (`max_link_capacity`, default `1`).

| Zone type | Entry cost | Behavior |
| --- | ---: | --- |
| `normal` | 1 turn | Standard zone (default) |
| `priority` | 1 turn | Preferred when candidate scores tie |
| `restricted` | 2 turns | 1 turn in transit on the link, then arrives (link is freed on arrival turn) |
| `blocked` | — | Impassable (never entered) |

| Target | Metadata | Default |
| --- | --- | --- |
| Zone | `zone=normal\|priority\|restricted\|blocked` | `normal` |
| Zone | `color=<single-word color>` | none |
| Hub | `max_drones=<positive int>` | `1` (`start`/`end` are unlimited) |
| Connection | `max_link_capacity=<positive int>` | `1` |

## Algorithm

Plain shortest-path search only tracks *where* a drone is, which breaks when a zone is full at turn 3 but free at turn 4. Fly-in uses **Space-Time A*** combined with **Cooperative Pathfinding** reservations:

```mermaid
flowchart TD
    START(["Start"]) --> PRE["1. Backward<br/>Dijkstra<br/>min turns to<br/>goal per zone"]
    PRE --> INIT["2. Next drone<br/>Begin at start<br/>on turn 0"]

    subgraph ASTAR["Space-Time A*"]
        INIT --> EMPTY{"No options?"}
        EMPTY -->|"No"| PICK["Pick candidate<br/>with lowest<br/>estimated end"]
        PICK --> GOAL{"At end?"}
        GOAL -->|"No"| EXPAND["Check schedule<br/>Add free moves<br/>and waiting"]
        EXPAND --> EMPTY
    end

    EMPTY -->|"Yes"| NG(["No valid route"])
    GOAL -->|"Yes"| SAVE["3. Build route<br/>(+Transit)<br/>Save to table"]
    SAVE --> DONE{"All done?"}
    DONE -->|"No"| INIT
    DONE -->|"Yes"| OK(["Schedule done"])
```

1. **Time in the search state:** Each node is `(turn, zone_name)` (`_SearchState`). Waiting in place is modeled as a normal 1-turn transition to `(turn + 1, same_zone)`, so the search naturally compares waiting against taking a detour.
2. **Precomputed heuristic (`f = g + h`):** Before planning any drone, a single backward weighted search from `end` computes `min_turns_to_goal[zone]` (reused across all drones). Each candidate is scored by `f = turn + min_turns_to_goal[zone]` (`g`: turns elapsed so far, `h`: estimated turns remaining), picking the lowest `f` first and breaking ties in favor of `priority` zones.
3. **Cooperative reservations (`RouteSchedule`):** Drones are planned sequentially by ID. Each confirmed route reserves `(turn, zone)` and `(turn, sorted(zone_a, zone_b))` slots—sorting endpoints ensures bidirectional traffic shares one link capacity.
4. **2-turn `restricted` moves:** Entering a `restricted` zone inserts a `Transit(origin, destination)` step between turns. The connection is reserved on the departure turn and freed on the arrival turn, allowing the next drone to begin crossing immediately while keeping the mid-flight drone off both zones.

## Visualizer

The mandatory visual representation requirement is fulfilled by the **colored terminal output** (`rendering/terminal.py`), which colors each destination zone name (including both endpoints of a `Transit` link and per-character `rainbow` gradients) using ANSI 24-bit RGB codes while keeping the exact turn-by-turn format required by the subject.

> **Note on the GUI (`--gui`):** The optional **Flet** GUI was vibe-coded with AI solely as a helper to make peer review and schedule inspection easier to follow, and is **not intended to be graded**. Launching `--gui` replays the same schedule graphically—revealing parallel route splits, bottlenecks, waiting turns, and `Transit` states at a glance.

- **Faithful geometry:** Zones keep their map coordinates with preserved aspect ratio and adapt smoothly to window resizing.
- **Readable layout:** 2–6 drones on the same zone arrange in a regular polygon; 7+ collapse into a numbered crowd badge so crowded hubs stay clean. Hover tooltips show full zone, connection, and drone details without cluttering the map with labels.
- **Why Flet:** Built-in declarative position animation (`ft.Animation`), responsive layout, and ready-made playback widgets avoid manual redraw loops needed in `tkinter`.

| Visual cue | Meaning |
| --- | --- |
| Fill / outline color | Zone `color=` (or `rainbow` sweep) / zone type |
| Dashed outline | `restricted` or `blocked` zone |
| Larger circle + badge | `START` / `GOAL` hub |
| Line thickness | Connection `max_link_capacity` |
| White dot / numbered dot | Single drone / 7+ drones stacked |

| Control | Action |
| --- | --- |
| `→` / `←` | Step one turn forward / back |
| `Space` | Play / pause |
| `Home` | Jump to turn 0 |
| Speed button | Cycle `1x`, `2x`, `4x`, `0.5x` |
| Slider | Seek to any turn |

## Performance

Every provided map—including the optional challenger map—reaches the exact v3.1 optimum:

| Map | Drones | Turns | Optimum | Status |
| --- | ---: | ---: | ---: | :---: |
| Easy — Linear path | 2 | 4 | 4 | Exact |
| Easy — Simple fork | 4 | 4 | 4 | Exact |
| Easy — Basic capacity | 4 | 4 | 4 | Exact |
| Medium — Dead end trap | 5 | 8 | 8 | Exact |
| Medium — Circular loop | 6 | 10 | 10 | Exact |
| Medium — Priority puzzle | 5 | 6 | 6 | Exact |
| Hard — Maze nightmare | 8 | 13 | 13 | Exact |
| Hard — Capacity hell | 12 | 16 | 16 | Exact |
| Hard — Ultimate challenge | 15 | 26 | 26 | Exact |
| Challenger — The Impossible Dream | 25 | **43** | **43** | **Exact** |

## Project Structure

```text
src/fly_in/
├── main.py                 # CLI entry point
├── models/                 # Pydantic models (Map, Zone, Connection)
├── parsing/                # Line parser and MapBuilder
├── routing/
│   ├── route_planner.py    # Space-Time A* & backward distance table
│   └── route_schedule.py   # Routes and capacity reservations
└── rendering/
    ├── terminal.py         # Required turn-by-turn stdout
    └── gui/                # Flet visualizer (timeline, layout, board)
```

Verified with **289 pytest tests**, `flake8`, and `mypy --strict`.

## Resources

- Python docs: [argparse](https://docs.python.org/3/library/argparse.html), [heapq](https://docs.python.org/3/library/heapq.html), [dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Pydantic](https://pydantic.dev/docs/validation/latest/get-started/) & [Flet](https://flet.dev/docs)
- [A* Search Algorithm — Wikipedia](https://en.wikipedia.org/wiki/A*_search_algorithm)
- [Cooperative Pathfinding — David Silver](https://cw.fel.cvut.cz/b211/_media/courses/b3m33mkr/coop-path-aiwisdom.pdf)

### AI Usage

| Area | How AI was used |
| --- | --- |
| Subject reading | Clarifying requirements and scoring rules |
| `routing/` | Discussing Space-Time A* and reservation design, then reviewing the code |
| `parsing/`, `models/` | Brainstorming malformed inputs and edge cases |
| `rendering/gui/` | Vibe-coded with AI as a review/inspection helper (out of grading scope; mandatory visualization is in `terminal.py`) |
| `tests/` | Generating test cases from edge cases |
| `Makefile`, docstrings, `README.md` | Drafting and refining documentation |

All output was verified against the subject using the 289-test suite, `flake8`, `mypy --strict`, and all provided maps. The author takes full responsibility for understanding, explaining, and maintaining all graded code.

---

## Japanese

<details>
<summary><strong>日本語版を開く</strong></summary>

### 概要

**Fly-in** は、定員のあるゾーン（駅）と双方向のコネクション（橋）からなるネットワーク上で、複数のドローンをスタートからゴールまで最少ターンで運ぶ 42 の課題。

複数のドローンが同時に動くため、ゾーンやリンクの収容数、進入禁止（`blocked`）、進入に 2 ターンかかる制限ゾーン（`restricted`）をすべて守る必要がある。この実装では **Space-Time A*** と **予約方式（Cooperative Pathfinding）** を組み合わせ、混雑時に迂回や待機を自動で選べるようにした。

課題の要件どおり、`networkx` や `graphlib` などのグラフ用ライブラリは使わず、オブジェクト指向・型安全に実装し、`flake8` と `mypy --strict` をすべて通している。

### 実行方法

必要な環境：Python 3.10+、[uv](https://docs.astral.sh/uv/)

```sh
make install                                  # 依存関係をインストール
make run                                      # 既定の easy マップを実行
make run MAP=maps/hard/01_maze_nightmare.txt  # 任意のマップを実行
make gui MAP=maps/hard/01_maze_nightmare.txt  # Flet GUI 付きで実行
```

CLI から直接実行することもできる（`-g` / `--gui` でビジュアライザを表示）：

```sh
uv run fly-in maps/hard/01_maze_nightmare.txt --gui
```

| コマンド | 内容 |
| --- | --- |
| `make test` | pytest を実行（全 289 件） |
| `make lint` | `flake8` と `mypy` を実行 |
| `make lint-strict` | `flake8` と `mypy --strict` を実行 |
| `make debug` | `pdb` デバッガ付きで実行 |
| `make clean` | キャッシュを削除 |

### 入出力の例

マップは `nb_drones` から始まり、コネクションより先にすべてのゾーンを定義する。`#` 以降はコメント、角括弧 `[...]` が任意のメタデータ（ゾーン名に空白と `-` は使えない）。

**入力例**（`maps/easy/01_linear_path.txt`）：

```text
nb_drones: 2

start_hub: start 0 0 [color=green]
hub: waypoint1 1 0 [color=blue]
hub: waypoint2 2 0 [color=blue]
end_hub: goal 3 0 [color=red]

connection: start-waypoint1
connection: waypoint1-waypoint2
connection: waypoint2-goal
```

**出力例**（4 ターンで完了）：

```text
D1-waypoint1
D1-waypoint2 D2-waypoint1
D1-goal D2-waypoint2
D2-goal
```

1 行が 1 ターンを表し、そのターンに動いたドローンだけを出力する（待機中や到着済みは省略）。`restricted` へ移動中の 1 ターンは、リンクの両端を使って `D1-origin-destination` の形式で出力される。

#### マップの構成要素とゾーンの種類

- **ゾーンの役割**：`start_hub`（出発地点・容量無制限）、`end_hub`（到着地点・容量無制限）、`hub`（中継地点・既定容量 `1`）。
- **コネクション**：2 つのゾーンを結ぶ双方向リンク。両方向で同じ定員（`max_link_capacity`、既定 `1`）を共有する。

| ゾーン種別 (`zone=`) | 進入コスト | 振る舞い |
| --- | ---: | --- |
| `normal` | 1 ターン | 通常のゾーン（既定） |
| `priority` | 1 ターン | 評価値が同点のとき優先して選ばれる |
| `restricted` | 2 ターン | 1 ターン目はリンク上（移動中）、2 ターン目に到着（到着ターンにリンク解放） |
| `blocked` | — | 進入不可（通行止め） |

| 対象 | メタデータ | 既定値 |
| --- | --- | --- |
| ゾーン | `zone=normal\|priority\|restricted\|blocked` | `normal` |
| ゾーン | `color=<色名>` | なし |
| ハブ | `max_drones=<正の整数>` | `1`（`start`/`end` は無制限） |
| コネクション | `max_link_capacity=<正の整数>` | `1` |

### アルゴリズム（Space-Time A*）

通常の最短経路探索は「どのゾーンにいるか」しか見ないため、「ターン 3 は満員だがターン 4 なら空く」という状況を扱えない。そこで **Space-Time A*** と **予約方式（Cooperative Pathfinding）** を組み合わせ、次の流れと 4 つの仕組みで解いている。

```mermaid
flowchart TD
    START(["開始"]) --> PRE["① 逆向き探索<br/>ゴールまでの<br/>最短表を作成"]
    PRE --> INIT["② 次の機体<br/>startの0ターン<br/>から探索開始"]

    subgraph ASTAR["Space-Time A*"]
        INIT --> EMPTY{"候補が空?"}
        EMPTY -->|"いいえ"| PICK["合計見込みが<br/>最小の候補を<br/>取り出す"]
        PICK --> GOAL{"endに到着?"}
        GOAL -->|"いいえ"| EXPAND["予約表を確認<br/>空きの移動と<br/>待機を追加"]
        EXPAND --> EMPTY
    end

    EMPTY -->|"はい"| NG(["経路なし"])
    GOAL -->|"はい"| SAVE["③ 経路を復元<br/>(Transit挿入)<br/>予約表に記録"]
    SAVE --> DONE{"全機完了?"}
    DONE -->|"いいえ"| INIT
    DONE -->|"はい"| OK(["全経路完成"])
```

1. **探索状態に時間を入れる**：ノードを `(turn, zone_name)` とし、「その場で 1 ターン待つ」も移動と同じ選択肢として比べる。
2. **ゴールまでの距離表と評価値（`f = g + h`）**：全機の計画前にゴールから逆向きの重み付き探索を 1 回だけ行い、各ゾーンからの最短残りターン `min_turns_to_goal[zone]` を全機で使い回す。探索では **`f = 経過ターン (g) + ゴールまでの残り見積もり (h)`** が最小の候補から取り出し、同点のときだけ `priority` ゾーンを優先する。
3. **1 機ずつの予約台帳（`RouteSchedule`）**：ドローンを ID 順に 1 機ずつ計画し、確定した `(turn, zone)` と `(turn, sorted(zone_a, zone_b))` を予約する。両端をソートすることで双方向リンクの定員を共有する。
4. **`restricted` の 2 ターン移動**：経路復元時に `Transit(origin, destination)` を 1 ターン挟む。リンクは出発ターンに予約し、到着ターンに解放されるため、途中の駅定員を消費せずに次機が到着ターンから渡り始められる。

### 視覚表現（ターミナルカラー / GUI）

- **ターミナルカラー出力（必須要件の実装）**：各ゾーンの `color=` メタデータを ANSI 24bit カラーで標準出力に反映する（`Transit` 中は両端のゾーンをそれぞれの色で着色、`rainbow` は 1 文字ずつ虹色で表示）。
- **任意の Flet GUI（`--gui`・採点対象外）**：レビューや動作確認を見やすくするための補助ツールとして AI（バイブコーディング）で作成したものであり、**採点対象外**とする。
- **GUI の見やすさの工夫**：マップ座標の縦横比を保ったままリサイズ対応。同じゾーンに 2〜6 機いるときは正多角形に並べ、7 機以上は人数バッジにまとめて重なりを防ぐ。ゾーン名などはホバー時のツールチップで確認できる。
- **Flet を選んだ理由**：`ft.Animation` による滑らかな補間アニメーションやスライダー・リサイズ対応が標準で揃っており、`tkinter` のような自前の再描画ループが不要なため。

| 視覚要素 | 意味 |
| --- | --- |
| 塗りつぶし色 / 枠線色 | ゾーンの `color=`（または `rainbow` グラデーション） / ゾーン種別 |
| 破線の枠 | `restricted` または `blocked` ゾーン |
| 大きい円 + バッジ | `START` / `GOAL` ハブ |
| 線の太さ | コネクションの `max_link_capacity` |
| 白い点 / 数字つき点 | ドローン 1 機 / 7 機以上の集合表示 |

| 操作 | 動作 |
| --- | --- |
| `→` / `←` | 1 ターン進む / 戻る |
| `Space` | 再生 / 一時停止 |
| `Home` | ターン 0 に戻る |
| 速度ボタン | `1x` → `2x` → `4x` → `0.5x` 切替 |
| スライダー | 任意のターンへ移動 |

### 性能（提供マップの実行結果）

Challenger マップ（25 機）を含む提供マップ全 10 件すべてで、v3.1 の最適ターン数（Optimum）を達成した。

| マップ | ドローン数 | 実行結果（ターン） | 最適ターン (Optimum) | 判定 |
| --- | ---: | ---: | ---: | :---: |
| Easy — Linear path | 2 | 4 | 4 | 最適 |
| Easy — Simple fork | 4 | 4 | 4 | 最適 |
| Easy — Basic capacity | 4 | 4 | 4 | 最適 |
| Medium — Dead end trap | 5 | 8 | 8 | 最適 |
| Medium — Circular loop | 6 | 10 | 10 | 最適 |
| Medium — Priority puzzle | 5 | 6 | 6 | 最適 |
| Hard — Maze nightmare | 8 | 13 | 13 | 最適 |
| Hard — Capacity hell | 12 | 16 | 16 | 最適 |
| Hard — Ultimate challenge | 15 | 26 | 26 | 最適 |
| Challenger — The Impossible Dream | 25 | **43** | **43** | **最適** |

### ディレクトリ構成

```text
src/fly_in/
├── main.py                 # CLI エントリポイント
├── models/                 # Pydantic モデル（Map, Zone, Connection）
├── parsing/                # 1行パーサーと MapBuilder
├── routing/
│   ├── route_planner.py    # Space-Time A* と逆向き距離表
│   └── route_schedule.py   # 確定経路と容量予約台帳
└── rendering/
    ├── terminal.py         # 必須形式のターミナル出力（カラー対応）
    └── gui/                # Flet ビジュアライザ（timeline, layout, board）
```

`pytest` 全 **289 件**、`flake8`、`mypy --strict` をすべて通過している。

### 参考資料

- Python 公式ドキュメント：[argparse](https://docs.python.org/3/library/argparse.html)、[heapq](https://docs.python.org/3/library/heapq.html)、[dataclasses](https://docs.python.org/3/library/dataclasses.html)
- [Pydantic](https://pydantic.dev/docs/validation/latest/get-started/) / [Flet](https://flet.dev/docs)
- [A* Search Algorithm — Wikipedia](https://en.wikipedia.org/wiki/A*_search_algorithm)
- [Cooperative Pathfinding — David Silver](https://cw.fel.cvut.cz/b211/_media/courses/b3m33mkr/coop-path-aiwisdom.pdf)

#### AI の利用

| 対象 | AI の利用内容 |
| --- | --- |
| 課題の読解 | 要件や採点ルールの整理 |
| `routing/` | Space-Time A* と予約設計の議論、実装レビュー |
| `parsing/`, `models/` | 不正入力やエッジケースの洗い出し |
| `rendering/gui/` | レビュー・確認を見やすくするための補助ツールとしてバイブコーディングで作成（採点対象外。必須の視覚表現は `terminal.py` で実装） |
| `tests/` | エッジケースに基づくテストケース作成 |
| `Makefile`, docstring, `README.md` | ドキュメントの下書きと推敲 |

生成物はすべて 289 件のテスト、`flake8`、`mypy --strict`、提供マップ全件で検証している。採点対象コードすべての理解・説明・保守の責任は作者にある。

</details>
