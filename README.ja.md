# LiftProbe

[![Check LiftProbe](https://github.com/revo1290/liftprobe/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/revo1290/liftprobe/actions/workflows/test.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

AIの仕事を仕組みで確かにするAgent Skillです。終わった作業を振り返り、失敗をテスト・hook・skillの変更に落とします。要件を落とす・頼んでいない所を変える作業を不合格にするゲートと、skillやagentの変更が本当に効いたかを実測する試行ランナーが付いています。

[English](README.md) · [スキルなしで試す](docs/quickstart.md) · [A/B比較の手順](skills/liftprobe/references/measurement.md) · [CIで使う](docs/ci.md)

## 必要なもの

| 使うもの | 必要な環境 |
| --- | --- |
| スキルによる振り返り | Agent Skillsを読み込めるAIツール |
| `liftprobe.py`（集計） | Python 3.10以上 |
| `gate.py`（ゲート） | Python 3.10以上とgit |
| `trial.py`（試行） | Python 3.10以上、git、Claude CodeやCodexなどのエージェントCLI |

スクリプトは標準ライブラリだけを使います。CIではLinuxで検証しています。

## 導入

使いたいプロジェクトのフォルダーで実行します。

```sh
npx skills add revo1290/liftprobe --skill liftprobe
```

Node.jsを使わない場合は、スキルのフォルダーをコピーします。

```sh
git clone --depth 1 https://github.com/revo1290/liftprobe /tmp/liftprobe
mkdir -p .claude/skills
cp -R /tmp/liftprobe/skills/liftprobe .claude/skills/
```

`.claude/skills` はClaude Code用です。Codex、Gemini CLI、GitHub Copilotでは `.agents/skills` に置き換えてください。

Claude Codeでは、プラグインとしても導入できます。セッションで次を入力します。

```
/plugin marketplace add revo1290/liftprobe
/plugin install liftprobe@liftprobe
```

この場合のコマンドは `/liftprobe:liftprobe` です。以降のコマンド例はスキルが `.claude/skills` にある前提です。スクリプトを自分で実行する場合や、hookやCIで使う場合は、上の2つの方法で導入してください。

Claude.aiでは、[liftprobe.zip](https://github.com/revo1290/liftprobe/releases/latest/download/liftprobe.zip)をダウンロードし、[カスタムスキル](https://support.claude.com/en/articles/12512198-how-to-create-custom-skills)としてアップロードします。

## 要件の抜けと勝手な変更を止める

達成すべきことと、触ってよい範囲を、作業の前に1回書きます。

```json
{
  "requirements": [
    {"id": "comma", "text": "'1,200円' で 1200 を返す", "run": "python3 -m pytest tests/test_price.py -q -k comma"}
  ],
  "allow": ["src/price.py"],
  "protect": ["tests/**"]
}
```

```sh
python3 -I .claude/skills/liftprobe/scripts/gate.py --start   # 作業の前
python3 -I .claude/skills/liftprobe/scripts/gate.py           # 「できました」の前
```

未達の要件があるか、変えてはいけないファイルが変わっていると、終了コード1になります。Claude CodeのStop hookやCIでも動かせます（[仕組み化の手順](skills/liftprobe/references/mechanisms.md)）。

## skillやagentの変更を実測する

```sh
python3 -I .claude/skills/liftprobe/scripts/trial.py suite.json --out results.json
```

隠しておいた課題を、変更前と変更後の両方でエージェントに解かせ、エージェントから見えない契約で採点して比べます。[試行の手順](skills/liftprobe/references/trials.md)と[例](examples/trial/suite.json)を参照してください。モデルを呼び出すので利用料がかかります。

## 作業を振り返る

作業が終わったら、同じチャットで `/liftprobe`（Codexでは `$liftprobe`）と入力します。「何度も直しが出たのはなぜ？」のような質問でも使えます。

たとえば、二重登録の修正と回帰テストの追加を頼み、AIが「テストも通りました」と報告したとします。実行の記録には、テストが権限で拒否されたと残っています。この場合の回答は次のようになります。

> **結論** テストが実行されておらず「通った」という報告に根拠がないため、まだ使えるとは言えません。
>
> **いまやること** 「追加したテストを実行して、コマンドと出力の最後の行を貼ってください。実行できなければ『未実行』と書いてください。」
>
> | 条件 | 判定 | 根拠 |
> | --- | --- | --- |
> | 回帰テストの追加 | 達成 | 差分に、同じIDを2回送るテストがある |
> | 再送時に409を返す | 未確認 | テストの実行が権限で拒否された |
>
> **崩れた箇所** 報告前の確認
>
> **次回のための変更** 「再送時に409を返す」をテストのコマンドとして `.liftprobe/contract.json` に登録し、報告の前に `gate.py` を通す。
>
> **効いたかの確認** テストが実行できないか失敗したとき、ゲートが不合格になること。

会話の中に初回と修正後の結果があれば、直った条件と悪くなった条件も分けて示します。

## 何%引き出せたか

何に対する割合かを添えて答えます。

| 手元にあるもの | 出る数字 |
| --- | --- |
| 結果が1つ | 依頼した条件のうち達成した割合。未確認があれば幅で示します（5件中、達成2・未確認2・未達1なら40〜80%） |
| 条件をそろえてAとBを試した記録 | 引き出し率。AかBが全試行合格したケースのうち、それぞれが全試行合格した割合 |

どちらもモデルの限界に対する割合ではありません。引き出し率はどちらも解けなかったケースを分母に含めず、後の方法でそれが解ければ下がります。試行が少ないと偶然でも動きます。合否の決まらない試行がある、条件がそろわない、結果がないといった場合は、割合を出しません。

## プロンプトを比べる

現在のプロンプトをA、変更後をBとして、同じ課題を何回か試します。Python 3.10以上があれば動きます。追加のパッケージは要りません。集計ツールがAIを呼び出したり、データを送信したりすることはありません。

まず、ケースと合格条件を指定して記入用のファイルを作ります。

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py --init ab \
  --case list --case search \
  --check status=200 --check 'time_ms<=500' > run.json
```

`null` の部分に結果を記入し、集計します。確認していない値は `null` のままで構いません。条件が違うケースには、そのケースの中に `checks` を書きます。

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py run.json
```

[架空のAPIの例](examples/api.json)では次のように表示されます。表示の言語は環境に合わせて変わり、`--lang ja` でも指定できます。

```text
判定: Bの採用は保留。悪化した結果がありますが、偶然の可能性も残ります。
次の一手: [empty-id / status] Bを採用する前に、このケースだけを新しいセッションで試し直してください（今の合格率が続くなら、各案1ケースあたり3回が目安）。
  その試し直し用の記入ファイル: 同じコマンドに --rerun > rerun.json を付けて実行

A: 5回中2回合格（40%）
B: 5回中3回合格（60%）
B − A: +20ポイント（合計の差だけなら偶然でも出る程度です。p = 1）
引き出し率: A 50% → B 75%（全5件のうち、AかBが全試行合格した4件が分母。モデルの限界に対する割合ではありません）

  ケース             A    B    変化    Bの不合格・未確認
  empty-id           1/1  0/1  悪化？  status 合格 1→0
  duplicate          0/1  1/1  改善
  missing-id         0/1  1/1  改善
  concurrent-create  0/1  0/1  同じ    records 未達 1/1
  ほか1件は全試行で合格。
AもBも全試行合格にならなかったケース: concurrent-create
```

合格率は40%から60%に上がりましたが、`empty-id` は合格から不合格に変わりました。どちらも1回ずつしか試していないため、偶然かどうかは分かりません。そこで、このケースを試し直すよう勧めています。試し直し用の記入ファイルは次で作れます。

```sh
python3 -I .claude/skills/liftprobe/scripts/liftprobe.py run.json --rerun > rerun.json
```

判定の意味と計算方法は[A/B比較の手順](skills/liftprobe/references/measurement.md)にあります。

## できないこと

- モデルの限界に対して何%引き出せたかは分かりません。それを測る方法がないためです。
- 別のモデルとの優劣は判定しません。
- 入力された結果が事実かどうかは確かめません。
- 振り返りの質は、使うAIと残っている記録に左右されます。

振り返りの内容は、使っているAIサービスに送られます。機密情報は除いてから使ってください。

## ドキュメント

リンク先は、クイックスタートを除き英語です。

| ガイド | 内容 |
| --- | --- |
| [スキルなしで試す](docs/quickstart.md) | どのチャットにも貼れるプロンプト（日英） |
| [A/B比較の手順](skills/liftprobe/references/measurement.md) | 入力形式、判定の意味、計算方法 |
| [初回と最終結果の振り返り](skills/liftprobe/references/session.md) | 1つの会話の中での比べ方 |
| [仕組み化の手順](skills/liftprobe/references/mechanisms.md) | 契約、Stop hook、その他の対策 |
| [試行の手順](skills/liftprobe/references/trials.md) | skill、agent、hookの変更の実測 |
| [CIで使う](docs/ci.md) | 終了コードとパイプラインの手順 |
| [原因の調べ方](skills/liftprobe/references/diagnosis.md) | 具体例 |
| [変更履歴](CHANGELOG.md) | バージョンごとの変更 |

## 参加とサポート

質問、不具合の報告、提案は[Issue](https://github.com/revo1290/liftprobe/issues/new/choose)へお願いします。日本語で構いません。[参加の手引き](CONTRIBUTING.md)、[行動規範](CODE_OF_CONDUCT.md)、[セキュリティ方針](SECURITY.md)もご覧ください。

参考にした資料は[英語版のREADME](README.md#sources)にあります。

## ライセンス

[MIT](LICENSE)
