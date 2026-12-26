# manifest schema v1 たたき台

日付: 2026-12-26
状態: draft。レビュー反映済み。意味論の確定ではない。
基本思想: 構造だけが正しい。値や生成結果ではなく、文脈の中で保たれる構造を観測する。

## 目的

manifestは、Sign実装が同じ構造を写しているかを観測するためのケース台帳である。

- 入力、要求、実測を分ける。
- 判定に必要な入力・期待・規則は手元に置き、参照先消失で合否が変わらないようにする。
- alpha1/alpha2/core0.2への参照は来歴であり、依存ではない。
- 未確定ケースには期待値を置かない。
- 参照実装の未対応や多数決で期待値を更新しない。
- 必須集合の通過をSign全体への適合とは呼ばない。

## ファイル構成案

```text
conformance/
  README.md
  schema-v1.md
  manifest.schema.json
  releases/
    2026-12-26-cross-v1.json
  results/
    <run-id>.json
  ledgers/
    type-representation.md
    feature-support.md
    differences.jsonl
```

旧releaseはgit履歴だけに頼らず、不変名のreleaseファイルとして残す。

## manifest release

releaseファイルは1つのJSONオブジェクトとする。

必須字段:

- `kind`: `"manifest"`
- `schema_version`: `"1.0.0-draft"`
- `release`: release名。例 `2026-12-26-cross-v1`
- `created_at`: ISO日付
- `principle`: 基本思想。初版は「構造だけが正しい」
- `provenance_refs`: 出典キー辞書。repo、branch、完全commit SHA、取得日を持つ
- `scopes`: scope定義辞書
- `required`: scopeごとの必須項目配列。各項目は `case_id` と `item` の組である
- `cases`: case配列

## scope定義

scope名だけを置かない。各scopeは次を持つ。

- `version`: scope定義版
- `definition`: 何を対象とし、何を対象としないか
- `authority`: 権威出典の配列
- `observation_schema`: 観測形式版
- `definition_sha256`: 定義内容の正規化JSONに対するSHA-256。初版では算出方法を固定し、validatorで検査する

初版scope案:

- `cross-v1`: alpha1入口の読み・値規則、裁定例、確定した席の見本を対象とする。alpha2/core0.2固有の読み、record以降の観測、IO/import/address/streamは対象外。
- `read-alpha2-core02-v1`: alpha2/core0.2系の空白2つ以上、比較、空白1つの相対順を観測する。普遍的な読みとは呼ばない。sign-cがこの順序を採用する場合は未確定事項への暫定採用として記録し、A4回答時に見直す。

## case

caseは入力の同一性を表す。実行用UTF-8バイト列が変われば新IDにする。

必須字段:

- `id`: 不変ID。再利用しない
- `source`: 実行用source。空白、タブ、改行、括弧を保存する。末尾改行は付けないことを初版の約束とする
- `source_sha256`: sourceのUTF-8バイト列に対するSHA-256
- `copy_tier`: `short-excerpt` / `ruling-transcription` / `synthesized` / `bundled`。複写範囲・ライセンス観点の分類であり、`verbatim` はtransform側だけに残す
- `origin`: 入力の出典
- `rules`: scopeごとの要求配列
- `supersedes`: 置換する旧case ID配列。無ければ空配列

任意字段:

- `original_record`: 裁定や文書の原記録。例 `2*(3+(3<2))=6`
- `notes`: 人向け補足。判定には使わない

## origin

入力出典と規則の権威は分ける。

origin字段:

- `ref`: `provenance_refs` のキー
- `generation`: `alpha` / `alpha1` / `alpha2` / `core0.2` / `documents` / `ruling` / `synthesized` など
- `path`: repo内path。該当なしは `null`
- `lines`: 1始まりの行範囲 `[start, end]`。該当なしは `null`
- `blob_sha`: Git blob SHA。該当なしは `null`
- `excerpt_sha256`: 出典行バイト列のSHA-256。抜粋本文を置かない場合も置ける
- `date`: 出典日付。不明は `null`。捏造しない
- `transform`: `verbatim` / `shortened` / `whitespace-adjusted` / `synthesized` / `extracted`
- `transform_note`: 変換の補足
- `verified`: `static` / `execution` / `unverified`

## rule

ruleは、あるscopeでその入力に何を要求するかを表す。

必須字段:

- `scope`: scope名
- `item`: 観測項目。初版は `value` / `grouping` / `notice` / `refusal`
- `status`: `current` / `draft` / `archived` / `not-assessed`
- `decision`: `decided` / `undecided`
- `authority`: 権威種別配列。例 `ruling` / `formal-document` / `implementation-measurement` / `adopted-summary`
- `origins`: rule単位の複数origin。空配列の場合はcase originを継承しない。継承する場合は `inherit_case_origin: true` を明示する
- `coverage`: 何を証明するか。文字列配列
- `why`: なぜこの期待値か、またはなぜ割れているかの一文

条件付き字段:

- `expect`: `decision: "decided"` の場合のみ置ける。`undecided` に置いたらmanifestエラー
- `inherit_case_origin`: boolean
- `relation`: 関係観測の場合の対照case IDと比較項目

rules欠落の意味:

- caseに特定scopeのruleが無いことは、対象外を意味しない。既定は `not-assessed` とする。
- 対象外であることを明示したい場合は、`status: "not-assessed"` ではなく、将来の版で `out-of-scope` を追加するか、scope定義側で対象範囲を明示する。初版では欠落を対象外へ化けさせないため、validatorがscopeごとの未評価caseを列挙する。
- 必須caseに `not-assessed` ruleしか無い場合はmanifestエラーとする。

archived rule:

- `expect` を持ってよいが、比較器は評価しない。
- 旧読みの記録として残す。

## 観測形式v1

必須16件に必要な範囲だけを定義する。

値観測は行ごとの配列とする。定義行は値として数えない。比較対象は、非定義行の値、知らせ、拒否である。

値の型:

- `{"type":"int","value":"0"}`: 整数は十進文字列。JS numberやC int幅へ寄せない
- `{"type":"unit"}`: `!_` として観測される不在。整数0と区別する
- `{"type":"seq","items":[...]}`: 平らな並び
- `{"type":"product","factors":[...]}`: 因子境界を持つ積

初版へ入れないもの:

- record、関数値、文字列／文字、アドレス、ストリーム、IO、`.st`
- 内部木、命令数、AArch64命令列、ポインタ実アドレス

B1 grouping:

- 文書表記 `"[1 2] [3 < 4]"` をそのままexpectにしない。
- 初版案では関係観測にする。B1と明示括り版を別caseとし、値と知らせが一致することを `relation` で表す。
- ただし明示括り版のsource表記と値観測が確定するまでは、B1 grouping ruleは `decision: "undecided"` とし、expectを置かない。
- notice要否は別ruleとし、A4未回答のためundecidedのままにする。

## result

resultはmanifestとは別ファイルにする。

必須字段:

- `kind`: `"result"`
- `run_id`
- `manifest_release`
- `scope_definitions`: runnerが名乗るscopeと定義版
- `runner`: 名前、revision、adapter revision
- `environment`: OS/arch、ランタイム版、lockハッシュ、生成物ハッシュ、生成・起動コマンド
- `reproducibility`: `verified` / `unverified` と欠落項目
- `entries`: caseごとの結果

entry字段:

- `case_id`
- `source_sha256`
- `outcome`: `ok` / `refused` / `unsupported` / `error` / `missing`
- `values`: 観測値配列。読めない場合は欠測として `missing` と区別する
- `notices`: 知らせ配列
- `diagnostics`: 診断配列
- `refusal`: 段、理由、1始まり行

比較器:

- 必須scopeのdecided項目だけを評価する。
- okかつ一致で通過。
- 相違はfail。
- unsupported、error、missingは未通過として別計上する。
- gateが要求するscopeは、runnerが名乗らなくても必須である。gate外scopeは対象外であり、failではない。
- 前回runとの差分は生成物として出し、正本にはしない。

## validator検査案

- JSON schema適合
- case ID一意、再利用なし
- source_sha256一致
- undecided ruleにexpectが無い
- 必須caseが存在し、対象scopeでdecidedである
- scope定義版とdefinition_sha256が一致する
- current ruleにauthorityがある
- transformがenum内である
- copy_tierがある
- supersedes先が存在する、または外部旧release参照として明示されている
- 観測形式v1外の型がexpectに入っていない
- rules欠落caseをscopeごとに列挙する

## 未確定のまま残すもの

- B1 notice要否（A4）
- B1 groupingの関係観測で足りるか、構造化観測形式が要るか
- 単位形例外の横断裁定
- 複合値の `=` 同一性
- 長さ1切り出し
- `[[1 2] [3 4]]~` 平坦化
- H1のhole証拠範囲、H2
- S2 struct外部契約
- B4裸の `[]`
- U2世代横断診断
- record以降の観測形式
- 複写・ミラー保持・再配布のライセンス確認

## レビューレビュー反映（2026-12-26）

レビューを受け、実装前に次を固定する。

### status×decision行列

許容組合せは次だけとする。

- `current` + `decided`: expectまたはrelation必須
- `draft` + `decided`: expectまたはrelation必須。ただし必須集合には入れない
- `draft` + `undecided`: expectとrelation禁止
- `archived` + `decided`: expect可。比較器は評価しない
- `archived` + `undecided`: expectとrelation禁止
- `not-assessed` + `undecided`: expectとrelation禁止

`current` + `undecided`、`not-assessed` + `decided` はmanifestエラーとする。

### item別expect

- `value`: `expect.values` のみ
- `refusal`: `expect.refusal` のみ。lineは実行用source内1始まり
- `grouping`: expect禁止。decidedにする場合はrelation必須
- `notice`: 初版ではexpect禁止。notice観測形式が固まるまでundecidedのみ

relationは、対照caseが存在し、自己参照と循環が無く、itemsが `value` のみである場合に限る。比較方法は、両caseのvalues観測が完全一致することとする。notices比較は初版へ入れない。

valuesは定義行を除いた非定義行の順序配列とする。何が定義行かの判定はadapter境界として記録し、adapter間で分類が割れた場合は差分台帳へ残す。

空seq、空product、要素1個のseq、因子1個のproductは、観測可否が未確定のため初版expectでは禁止する。

### requiredとgate

requiredはcase ID配列ではなく、項目単位の配列とする。

```json
{"required": {"cross-v1": [{"case_id": "C1", "item": "value"}]}}
```

gate定義をmanifest側に置く。主張ごとに、必須scopeと必須項目を明示し、runnerがscopeを名乗らないことで門を回避できないようにする。

### hashと参照検査

- `definition_sha256` はnull禁止。算出対象はscope定義から `definition_sha256` 自身を除いたオブジェクトとし、キー昇順、空白なし、UTF-8の正規化JSONに対するSHA-256とする。
- releaseは `schema_sha256` を持ち、使用したmanifest.schema.jsonのバイト列ハッシュを記録する。
- scope名、origin ref、required case、relation case、supersedes先の存在をvalidatorで検査する。
- case ID重複、supersedes自己参照・循環、relation自己参照・循環をvalidatorで検査する。
- authorityとgenerationはenum化する。
- copy_tierは複写範囲・ライセンス観点の分類とし、`short-excerpt` / `ruling-transcription` / `synthesized` / `bundled` とする。`verbatim` はtransform側だけに残す。transformには `extracted` を追加する。
- license_statusをcaseに持たせ、初版は原則 `unconfirmed` とする。

### provisional adoption

暫定採用はmanifest rule字段ではなく、実装側の採用台帳に置く。manifestは中立な台帳とし、特定実装の採用状態を混ぜない。採用台帳は採用者、対象実装・版、採用範囲、見直し契機、期限、期限切れ時の扱いを持つ。

### resultと比較

result schemaを別ファイルで定義する。比較方法は次に固定する。

- values: 順序付き完全一致
- refusal: stage、reason、lineの完全一致
- notices/diagnostics: 初版では収集のみで合否比較しない。ただし欠測と空配列は区別する
- missing outcome、values欠測、空配列を区別する
- resultはscope定義版とdefinition_sha256を持つ

### validator変異テスト

validator検査は散文ではなく変異テスト集として固定する。最低限、次がすべて失敗することをテストする。

- decidedなのにexpectもrelationも無い
- undecidedにexpectがある
- status×decision行列外
- scopes辞書に無いscope
- itemとexpect形状の不一致
- case ID重複
- required項目のcase/rule欠落
- origin ref、relation case、supersedes先の欠落
- copy_tierとtransformの不整合
- 空seq/product、単独seq/product
- definition_sha256不一致
- schema_sha256不一致

### gateの機械可読な意味

gateは `mode` を持つ。`record` は必須項目の記録を要求し、通過までは要求しない。`pass` は必須項目の通過を要求する。claim自由文だけで記録と通過を区別しない。

### 変異集の正例と横断検査

変異集には拒否変異だけでなく、通らなければならない正例変異を入れる。全manifestを拒否するvalidatorを合格させないためである。

変異集はbaseのパスだけでなく `base_sha256` を持つ。exampleが編集されて添字pathの指すcaseが変わった場合、変異集自体を無効として扱う。

expected_error_codeは単一違反を原則とし、二重違反の変異は許容コード集合を持つ。

比較器と比較器用resultにも変異集を分ける。values順序、refusal行、必須entry欠落、archived ruleの誤評価、scope定義ハッシュ不一致、未知case entry、outcomeとvaluesの不整合を検査する。

release横断検査として、scope定義が変わればversion変更を必須とし、case ID再利用を禁止する。ハッシュは自己整合の証明であり、不変の証明ではない。

### excerpt_sha256算出方法

`excerpt_sha256` は、出典ファイルの行範囲を改行込みで連結したバイト列に対するSHA-256とする。最終行に改行が無いファイルでは、そのまま連結する。validatorが上流repoへアクセスできる場合は、blob_shaがcommit:pathと一致すること、excerptが行範囲と一致することを任意検査として行う。アクセス不能時は警告へ格下げし、manifest自体の合否は変えない。

gate名、mode、required_scopes、required項目が正本であり、claimは説明文である。claim自由文で主張を格上げしない。
