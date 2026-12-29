# LiftProbe

**今のモデルで、次は何を変えればもっと良い結果が出るか。**

[English](README.md) · [チャットで試す](docs/quickstart.md) · [評価方法とJSON仕様](skills/liftprobe/references/measurement.md) · [MIT](LICENSE)

LiftProbeはAIへの依頼とその結果を見比べ、どこまで達成できたか、次に何を変えるか、効果をどう確かめるかを返すAgent Skillです。モデルの名前が分からなくても、会話1件から診断できます。

> **例**　AIが回帰テストを追加した。実行権限がなかったのに「テストは通った」と報告した。
>
> **診断**　テストの追加は確認済み。動作は未確認。完了報告の根拠が欠けています。
>
> **次の依頼に加える一文**　「テストに成功したと報告する場合は、テスト名と実行結果を添えてください。権限で実行できなければ『未実行』と書き、未確認の動作を列挙してください。」
>
> **効果の確認**　権限を変えずに同じ作業を依頼し、テストの追加と正確な完了報告を両立できるか確認します。実際の動作は実行可能なCIで確認します。

## すぐ試す

導入済みの環境で、作業後に次のように依頼します。Codexなら `$liftprobe`、Claude Codeなら `/liftprobe` で呼び出せます。

> この作業でAIの性能をどこまで引き出せた？ 依頼と実際の結果を照合し、一番効果がありそうな変更を1つ、次回そのまま使える形で示して。

スキル機能がないチャットでは、[短い指示文](docs/quickstart.md)を使えます。モデルのAPIキーや履歴の一括共有は不要です。

## 導入

[Skills CLI](https://github.com/vercel-labs/skills) を使う場合は、導入先のプロジェクトで次を実行します。パスは展開したフォルダーに置き換えてください。

```sh
npx skills add /path/to/liftprobe --skill liftprobe
```

手動で導入する場合の手順も用意しています。

配布ファイルから始める場合は、保存先で次のコマンドを実行します。

```sh
git clone liftprobe-v0.2.0.bundle liftprobe
cd liftprobe
```

[スキルのフォルダー](skills/liftprobe)を、利用するプロジェクトに丸ごとコピーします。下記は現在のフォルダーに導入する例です。別のプロジェクトに導入する場合はコピー先のパスを変えてください。既に同名のフォルダーがあれば上書きしません。

```sh
# Codex、Gemini CLI、対応するGitHub Copilot
mkdir -p .agents/skills
test -e .agents/skills/liftprobe || cp -R skills/liftprobe .agents/skills/

# Claude Code
mkdir -p .claude/skills
test -e .claude/skills/liftprobe || cp -R skills/liftprobe .claude/skills/
```

## 初回も修正後も2件合格。それでも内容は変わっている

[CSV出力の架空の会話](examples/session.json)では、10件のデータを500ms以内に出力し、金額を整数にするよう頼みました。BOMは後から加えた条件です。

| 条件 | 初回 | 修正後 | 判定 |
| --- | --- | --- | --- |
| ヘッダー | 正しい | 正しい | 維持 |
| 金額は整数 | 小数 | 整数 | 改善 |
| データ10件 | 10件 | 9件 | 悪化 |
| 10件で500ms以内 | 計測なし | 9件で430ms | 未確認 |
| BOM | 依頼前 | あり | 追加要件として達成 |

**次に加える指示**　「提出前にヘッダーを除くデータが10件あるか確認し、金額が整数でBOM付きのままか再点検してください。その10件で出力時間を測ってください。」

同じ会話に人が途中で介入した場合は、[初回と修正後の変化](skills/liftprobe/references/session.md)を記録します。独立した比較実験で悪化を検出するには、[CI向けの判定](docs/ci.md)も使えます。

## どこまで測れるか

| 手元にあるもの | 返す内容 |
| --- | --- |
| プロンプトや設定だけ | 気になる点、修正案、検証の手順。成果の採点は保留 |
| 会話や成果物が1件 | 条件ごとの達成・未達・未確認、根拠、次に試す変更 |
| 会話内の修正履歴 | 初回から維持できた条件、修正で直った条件、悪化、後から増えた要件 |
| 同じモデルで条件をそろえた比較結果 | 合格率の差、改善・悪化したケース、両案のどちらかで達成できた範囲 |
| モデルの版が不明、実行条件が違う | 構成ごとの結果と、比較に足りない情報 |

### 合格率が上がっても、採用を待つ理由がある

[APIの架空データ](examples/api.json)では、依頼に「仕様にある応答を提出前にひとつずつ確認する」と追加した場合を扱います。各ケースを各案で1回ずつ試した想定です。

| ケース | A 現状 | B 確認指示を追加 |
| --- | --- | --- |
| 初回登録 | 合格 | 合格 |
| 同じIDで再登録 | 不合格 | 合格 |
| IDの指定なし | 不合格 | 合格 |
| IDが空文字 | 合格 | 不合格 |
| 同時登録 | 不合格 | 不合格 |
| **合格数** | **2/5** | **3/5** |

合格率は40%から60%へ**20ポイント上昇**しました。2件改善した一方、空文字の扱いが悪化しています。まず空文字の失敗を調べ、両方で失敗した同時登録も検証対象に残します。

「今のやり方でどこまで引き出せたか」の目安として、AかBの少なくとも一方で合格した4件のうち、Aでも合格したのは**2件**と示します。どちらも合格しなかった1件は別に示します。複数回試した場合は、各案で全試行に合格したケースだけをこの集計に含めます。どちらにも該当するケースがなければ算出しません。

この数え方はLiftProbe独自のものです。別々の方法で出た成功を合わせた範囲なので、単一の方法で全件成功できる保証はありません。モデルの理論上の限界や、一般的な性能発揮率は推定できません。

## ローカルで集計する

Python 3.10以上の標準ライブラリだけで動きます。会話からの診断にPythonは不要です。

```sh
python3 -I skills/liftprobe/scripts/liftprobe.py examples/session.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/api.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/retrieval.json --json
python3 -I skills/liftprobe/scripts/liftprobe.py - < examples/image.json
python3 -I skills/liftprobe/scripts/liftprobe.py examples/unmatched.json
```

実例はすべて架空です。検索の速度と正解率、画像の目視評価と証拠不足、音声認識モデルの版が異なる場合も収録しました。集計ツールは入力済みの測定結果を採点します。モデルを呼び出したり、履歴を収集したり、データを送信したりする機能はありません。集計ツールは判定結果から次の確認事項を1つ返します。スキルを読み込んだAIが実際の状況に沿って、具体的な修正案に落とし込みます。

## 対応範囲と限界

- **評価対象**　テキスト、コード、画像、音声、検索、分類など、結果を確認できるモデル。出力を直接読めない環境では、人の評価や外部の測定値を入力します。
- **実行環境**　スキルを読み込めるエージェント、または指示文に従えるチャット。モデルごとの専用接続や全製品の実機検証は含みません。
- **比較条件**　モデルの版、課題、採点基準、固定する環境と予算、試行数をそろえ、変えるのは1項目にします。入力された実験条件が事実かどうかは利用者が確認します。
- **データ**　公開してよい例だけを共有してください。利用中のチャットにはそのサービスのデータ処理条件が適用されます。

評価設計の参考にした[Agent Skillsの評価手順](https://agentskills.io/skill-creation/evaluating-skills)、[OpenAIの評価ガイド](https://developers.openai.com/api/docs/guides/evaluation-best-practices)、[Anthropicのエージェント評価解説](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)と、[各クライアントの公式資料](README.md#related-work-and-sources)を参照できます。
