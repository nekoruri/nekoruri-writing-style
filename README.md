# nekoruri-writing-style

nekoruri（同人サークル「めもおきば」）の日本語執筆・表現調整・推敲のためのポータブル・エージェントスキルと決定論的補助CLIです。

『AIエージェントが見つけたサーバーレス』初版〜第2版で構築した文体基準（v2.0）・表記統一規則・候補検出ツールと、めもおきばブランドガイドライン、「世界観」メモ、および公開ライティング規範の知見を統合し、特定の書籍リポジトリへ依存しない汎用構成にまとめました。技術書・技術同人誌、Zenn記事・技術ブログ、サークルWeb・イベント告知、README・実用ドキュメントで共通利用できます。

## 判断の優先順位（3層＋媒体プロファイル）

編集判断が衝突したときは、常に上位の層を優先します。

1. **第1層（最優先）: 日本語の一般的なルールとして正しいこと**
   係り受け・主述対応・ガーデンパス文の抑止、英語慣用句の直訳比喩や無生物主語擬人化・換喩圧縮と冗長な節・連用形和語造語の整理、推敲前後での意味・事実・条件・確度の6点保全（捏造ゼロ）と因果の機構・帰結の明示。
2. **第2層: 想定読み手に対して読みやすいこと**
   「使ってから、仕組みを知る」導入順と1段ずつの足場、話題テストによる進行実況・空句・段落末贅肉の除去、読点の重み付け、口語技術動詞（「効く」「深掘り」等）の具体動作化、定着技術語の尊重と通常説明での日常比喩の抑制。
3. **第3層: 私（nekoruri / めもおきば）ならではの表現文体であること**
   身近な技術からCSの知恵への入口をつくる骨格（具体→分解→輪郭と差異の二段読み→判断と証拠→短い着地）、勝負どころ3箇所への比喩・抽象化の集中、盛らない誠実なです・ます調と「私」の一人称、本人体験のAI創作禁止、汎用表記ベースライン。
4. **媒体別プロファイル（`book` / `article` / `announce` / `reference`）**
   見出し型、ダッシュ、括弧、太字ラベル付き箇条書き（読み物では原則使わず、`reference` プロファイルのみ許容）などを媒体に合わせて切り替え。

## ディレクトリ構成

```text
nekoruri-writing-style/
├── .github/
│   └── workflows/
│       ├── ci.yml                             # 単体テスト・ルール自己検証のCI
│       └── release.yml                        # タグのpushでGitHub Releaseを公開
├── AGENTS.md                                  # リポジトリ編集時のエージェント規約
├── CHANGELOG.md                               # 版ごとの更新履歴
├── LICENSE                                    # MIT License
├── README.md
├── skills.sh.json                             # npx skills 探索設定
├── docs/
│   └── adr/
│       ├── 0001-portable-writing-style-skill.md
│       └── 0002-release-versioning.md
├── scripts/
│   └── build_release.py                       # 配布用ZIPとリリースノートの生成
├── skills/
│   └── nekoruri-writing-style/
│       ├── SKILL.md                           # スキル本体（優先順位・鉄則・作業手順）
│       ├── references/
│       │   ├── layer1-correctness.md          # 第1層: 構文・翻訳調排除・換喩展開・6点意味保全
│       │   ├── layer2-readability.md          # 第2層: 足場・話題テスト・読点の重み・段落末5型・用語
│       │   ├── layer3-nekoruri-voice.md       # 第3層: 世界観の3つの問い・二段読み・勝負どころ3箇所・表記
│       │   └── media-profiles.md              # 媒体別プロファイル（book / article / announce / reference）
│       └── scripts/
│           ├── style_tool.py                  # 非強制の候補・表記・前後差分検査CLI（Python 3.12+ 標準ライブラリ）
│           └── rules.json                     # hit/ok セルフテスト例付きルール辞書（28ルール）
└── tests/
    ├── test_publish.py                        # 公開処理の中断・再実行・競合のテスト
    ├── test_release.py                        # ZIPの内容と展開後の動作、更新履歴の検証
    └── test_writing_style_skill.py            # 単体・プロファイル切替・差分・独立コピー動作テスト
```

## スキルを導入する（`npx skills` 対応）

```sh
# GitHub から導入する例
npx skills add nekoruri/nekoruri-writing-style \
  --skill nekoruri-writing-style \
  -a codex -a claude-code -a grok -a antigravity
```

書籍の執筆中など、推敲の判断基準を揃えておきたい場合はタグで版を指定します。たとえば初回の `v0.1.0` を使う場合は、次のように指定します。

```sh
npx skills add nekoruri/nekoruri-writing-style@v0.1.0 \
  --skill nekoruri-writing-style -a codex
```

手動で導入する場合は、[GitHub Releases](https://github.com/nekoruri/nekoruri-writing-style/releases) から `nekoruri-writing-style-vX.Y.Z.zip` をダウンロードし、展開した `nekoruri-writing-style/` ディレクトリをエージェントのスキル置き場にコピーします。

実例コーパス（`twitter-writing-corpus` の `nekoruri-write-with-corpus`）とは疎結合になっています。DBがない環境でも本スキル単体で完結し、`NEKORURI_WRITING_CORPUS_DB` がある環境では過去原稿の文体見本も併用できます。

## 補助CLI（`style_tool.py`）の使い方

Python 3.12 以上の標準ライブラリのみで動作します。**合否判定や点数付けは行わず、読む場所と判断の問いを返します**（候補が何件あっても `check` / `diff` の終了コードは `0`）。

```sh
TOOL=skills/nekoruri-writing-style/scripts/style_tool.py

# 1. 原稿の表現候補・判断の問い・汎用表記・構造密度を確認する
#    --profile は book | article | announce | reference（既定: article）
python3 "$TOOL" check draft.md --profile article

# 2. 推敲前後の原稿を比較し、新出の数値・英字語（捏造検知）、意味標識の増減、新出候補を確認する
python3 "$TOOL" diff before.md after.md --profile book

# 3. 個人ルールを hit/ok 検証付きで ~/.config/nekoruri-writing-style/user_rules.json へ追加する
python3 "$TOOL" add-rule \
  --id user-funi-ochiru \
  --title '気取った言い回し「腑に落ちる」' \
  --layer layer2 \
  --pattern '腑に落ち' \
  --question '「納得した」「理由が分かった」で書けますか。' \
  --hit 'ようやく理由が腑に落ちました。' \
  --ok 'ようやく理由が分かりました。'

# 4. 同梱ルールおよび個人ルールの hit/ok 自己検証を実行する
python3 "$TOOL" self-test
```

## テストを実行する

CIと同じ単体テストとルールの自己検証を手元で行うには、リポジトリのルートで次のコマンドを実行します。

```sh
python3 -m unittest discover -s tests -v
python3 skills/nekoruri-writing-style/scripts/style_tool.py self-test
```

PRのCIでは、配布用の `actions/upload-artifact` と `actions/download-artifact` の固定SHAも確認します。更新時は `release.yml` の `uses:` に、各Actionの公式タグが指すコミットの完全なSHAと、対応する版のコメント（`# vX.Y.Z`）をセットで記載してください。

## リリース手順

1. [バージョンの決め方](docs/adr/0002-release-versioning.md)に従い、[更新履歴](CHANGELOG.md)の先頭に `## vX.Y.Z` という見出しとリリース本文を追加します。見出しにはタグ名だけを書きます。
2. PRで変更を確認し、CIが通ったら `main` にマージします。
3. 作業ツリーがクリーンな状態で、次の例の `tag` を公開する版に合わせます。対象コミット、生成したZIP、`dist/release-notes.md` を確認します。

```sh
tag=v0.1.0
git switch main
git pull --ff-only origin main
git log -1 --oneline
python3 scripts/build_release.py "$tag"
```

4. 確認したコミットに注釈付きタグを打ち、そのタグだけをpushします。

```sh
git tag -a "$tag" -m "Release $tag" HEAD
git push origin "refs/tags/$tag"
```

[Releaseワークフロー](https://github.com/nekoruri/nekoruri-writing-style/actions/workflows/release.yml)は、新しいタグをpushしたときに起動します。タグ名の形式と、対象コミットが `main` の履歴に含まれることを確認してから、CIを再実行します。読み取り専用のジョブでZIPを生成し、展開したCLIを検証します。公開ジョブではタグの参照先を再確認し、検証済みのZIPと更新履歴の該当箇所を使ってGitHub Releaseを公開します。

### 公開処理を再実行する

通信エラーなどで止まった場合は、GitHub Actionsで元の実行を開き、**Re-run failed jobs** を選びます。元の成果物が取得できない場合は **Re-run all jobs** でZIPから作り直します。タグを再度pushする必要はありません。

| GitHub Releasesの状態 | 再実行時の動作 |
| --- | --- |
| 対象の版がない | Draftを作成し、ZIPを添付して公開します。 |
| 同じ実行で作成したDraftがある | ZIPがなければ添付し、検証済みのZIPがあればそのまま公開します。 |
| 公開済み | Immutableで、ZIPの名前、サイズ、SHA-256が一致すれば、書き込みをせずに成功します。公開後に編集したタイトルや本文も残ります。 |
| 別のDraft、想定外の添付ファイル、ZIPの不一致などがある | 自動処理を止めます。タグ、Draftの作成者と内容、添付ファイルを確認してください。 |

ZIPのアップロードが中断され、添付の状態が `starter` のまま残ると、ワークフローは添付を削除せずに停止します。アップロード中の処理がないことを確認し、該当するDraftに残った未完了の添付だけを手動で取り除いてから再実行してください。公開済みの配布物を修正する場合は、新しい版を作成します。

公開処理中は、ほかのジョブや手元から同じDraftを編集しないでください。最終確認と公開は別々のAPI呼び出しです。公開結果の検証に失敗したときは、すでに公開された可能性があるため、先にGitHub Releasesを確認します。

## 参考・謝辞（References / Acknowledgements）

本スキルの設計および観点の整理にあたり、自身の書籍執筆で培った基準に加え、以下の公開スキル・記事から多くの着想を得ました。コード・ルール辞書・本文はいずれも独自に実装・記述していますが、公開してくださった各著者に感謝します。

- k16shikanoさん — [japanese-tech-writing](https://gist.github.com/k16shikano/fd287c3133457c4fd8f5601d34aa817d) / [cognitive-rhythm-writing](https://gist.github.com/k16shikano/eb2929f13ed19c97188393d297be8432)
- cojiさん — [natural-japanese](https://github.com/coji/natural-japanese)
- AnIT012さん — [nihongo](https://github.com/AnIT012/nihongo)
- nanaismさん — [yomiyasu](https://github.com/nanaism/yomiyasu)
- minorun365さん — [unslop-ai-text](https://github.com/minorun365/unslop-ai-text)
- piijeyさん — [「AIくささ」の指摘まとめ 2026年版](https://qiita.com/piijey/items/5e60a15028b305d2f285)
- Ryuking1228さん — [anti-ai-writing-ja](https://github.com/Ryuking1228/anti-ai-writing-ja)
- Atsushi Nakamura (nuits_jp)さん — [生成AIの言う「正本」は、だいたい「しょうほん」](https://zenn.dev/nuits_jp/articles/2026-09-14-shohon-or-seihon) / [なぜ正本という表現は好ましくないか](https://zenn.dev/nuits_jp/articles/2026-12-24-why-avoid-shohon)

## 関連文書

- [ADR 0001: 書籍執筆で確立した文体基準を3層優先順位と媒体別プロファイルを持つポータブル表現調整スキルへ切り出す](docs/adr/0001-portable-writing-style-skill.md)
- [ADR 0002 スキルの配布単位とバージョン管理](docs/adr/0002-release-versioning.md)

## ライセンス

[MIT License](LICENSE)
