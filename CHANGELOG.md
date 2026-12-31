# 更新履歴

## v0.2.0

推敲時の判断基準と作業手順を見直し、`SKILL.md` および第1層から第3層の参照文書を更新しました。

- 第1層に、一読で係り先を取り違える文（ガーデンパス文）の回避、動作の主体や係り先が複数に読める曖昧な文の扱い、間延びした疑問節や形式名詞節の名詞化、「重要だ」「ポイントだ」で要因だけを出して止めず帰結を書く基準を追加しました。あわせて `Single Source of Truth` の訳語としての「正本」の位置づけと、固有の文書名・データ名や同期手順を「正本」の一語で省かない注意を整理しました。
- 第2層に、検証や体験の流れとして必要な試行錯誤の経緯を残し、下書き時の作業痕跡（チャットの応答文、プロンプト条件の復唱、未定義の仮名、下書きメモ）を取り除く基準を追加しました。
- 第3層の否定と対比の基準を見直し、「AではなくB」を両者の境界や輪郭の説明に必要な場合へ絞るとともに、文脈から外れた唐突な否定と挙動の誤認を防ぐ否定の切り分けを明記しました。
- `SKILL.md` の推敲手順で、段落構成の組み替えを個々の語句調整より先に行うことと、通読時にAI常套句の除去よりも原文のニュアンス維持を優先することを明記しました。

今回の観点整理にあたり、以下の公開記事・スキルを参考にしました（本文・例文はいずれも独自に記述しています）。

- piijey: [「AIくささ」の指摘まとめ 2026年版](https://qiita.com/piijey/items/5e60a15028b305d2f285)
- Ryuking1228: [anti-ai-writing-ja](https://github.com/Ryuking1228/anti-ai-writing-ja)
- Atsushi Nakamura (nuits_jp): [生成AIの言う「正本」は、だいたい「しょうほん」](https://zenn.dev/nuits_jp/articles/2026-09-14-shohon-or-seihon) / [なぜ正本という表現は好ましくないか](https://zenn.dev/nuits_jp/articles/2026-12-24-why-avoid-shohon)

`npx skills` でこの版を指定して導入できます。

```sh
npx skills add nekoruri/nekoruri-writing-style@v0.2.0 --skill nekoruri-writing-style
```

手動で導入する場合は、添付の `nekoruri-writing-style-v0.2.0.zip` を展開し、`nekoruri-writing-style/` ディレクトリを利用するエージェントのスキル置き場にコピーしてください。

## v0.1.0

めもおきばの技術書や記事で使ってきた文体基準を、ほかの執筆プロジェクトにも導入できるスキルとしてまとめました。

- 日本語としての正しさ、読み手にとっての読みやすさ、nekoruri らしい表現の順で、推敲時の判断基準を整理しました。
- 書籍、記事、告知、リファレンスの4種類の媒体に合わせて、見出しや箇条書きなどの扱いを切り替えられます。
- Python 3.12 以上で使える補助CLIを同梱しました。28件のルールで見直す箇所を探し、推敲前後の原稿を比較できます。個人用のルールの追加と自己検証にも対応しています。

`npx skills` でこの版を指定して導入できます。

```sh
npx skills add nekoruri/nekoruri-writing-style@v0.1.0 --skill nekoruri-writing-style
```

手動で導入する場合は、添付の `nekoruri-writing-style-v0.1.0.zip` を展開し、`nekoruri-writing-style/` ディレクトリを利用するエージェントのスキル置き場にコピーしてください。
