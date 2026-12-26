# manifest validator変異テスト

基本思想は「構造だけが正しい」。manifestは真理そのものではなく、期待値と来歴の台帳である。

`mutation-cases.json` は、見本release `releases/2026-12-26-example.json` に対する変異集である。各変異は `operations` を順に適用して作り、validatorはすべて拒否しなければならない。

## 適用方法

- `path` はJSONオブジェクトのキーまたは配列添字の列である。
- `replace` と `add` は `value` で置き換える。既存キーが無い場合も追加する。
- `remove` は対象を削除する。
- 変異後のmanifestは、JSON Schemaで落ちてもvalidatorで落ちてもよい。ただし最終validatorは `expected_error_code` に対応する理由で拒否しなければならない。
- `caught_by_json_schema` は2026-12-26時点の実測記録であり、合格条件ではない。schemaが変わっても、変異が拒否されること自体が合格条件である。

## 現在の内訳

49件中、JSON Schemaだけで落ちるものが14件、validator側の参照・ハッシュ・整合検査が必要なものが35件である。正例変異は4件ある。

validator側で必要な検査は、未定義scope、case ID重複、required欠落、origin ref欠落、relation欠落・自己参照、supersedes欠落・自己参照、copy_tier×transform不整合、definition/schema/sourceハッシュ不一致、gate scope欠落である。

validator実装では、この変異集を合格条件とし、散文の解釈で検査を増減させない。

比較器変異集 `comparator-mutation-cases.json` とresult変異集 `result-mutation-cases.json` も分けて置く。base_sha256が一致しない場合、変異集自体を無効として扱う。
