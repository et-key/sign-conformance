# Sign 適合テストの実行

Python 3.12 と jsonschema を使う。検証と比較はオフラインで完結する。

```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python conformance.py releases/2026-12-26-cross-v1.json --previous releases/2026-12-26-example.json
python conformance.py releases/2026-12-26-cross-v1.json --result results/alpha1.json --gate alpha1-gate
```

見本は変異試験の基準。出典の重複指定を解消し、公開出典から追えるように cross-v1 の定義版を 2 に更新した。tests/mutation-cases.json の base_sha256 はこの見本のバイト列を指す。excerpts.json は固定した Git blob ID と行範囲ごとの抜粋ハッシュ。未登録の範囲は上流との一致を保証しない。旧版との整合検査には --previous を必要な回数指定する。

必須16項目、差分6件、観測用対照2件を分ける。未評価の一覧は scope 別に出力する。gate は呼び出し側で指定し、result の自己申告と照合する。record は各必須項目の記録を確認する。unsupported と error は記録として数え、欠落と missing は数えない。pass は各必須項目の一致を求める。どちらも個別の不一致や未通過は表示する。通過は指定された集合だけに適用する。

## 実測の再現

Node.js 24 と npm 11 を使用。公開の Sign から次のファイルだけを空の作業ディレクトリ ROOT に同じ相対パスで用意する。ソースは配布物に含めない。

- main @ 8335f5339292003abc8b9bbc941d2423d43fa622 から adapter/sources.json の alpha1、alpha2 のファイル、および alpha1/javascript/test/interpret.test.js の冒頭34行。試験は実行せず、26–34行の STD 定義だけをハッシュ照合して読み取る。
- experimental/core-v02 @ f00bb07bb484360b099a3e295ee1195c8e5f1883 から同じ一覧の experimental 以下。評価に必要な三つの TypeScript モジュールだけをビルドする。
- adapter/package.json と adapter/package-lock.json を ROOT 直下にコピーする。

信頼できるソースを使い、ROOT で実行する。

```sh
npm ci --ignore-scripts
(cd alpha1/javascript && npm run build:parser)
(cd alpha2/javascript && npm run build:parser)
(cd experimental/core0.2 && ../../node_modules/.bin/tsc)
```

適合テストのリポジトリ直下で実行する。ROOT と OUTPUT はディレクトリ、REV は adapter/run.mjs の Git blob ID（git hash-object adapter/run.mjs） に置き換える。再現時は results/alpha1.json の runner.adapter_revision を使う。

```sh
node adapter/run.mjs ROOT OUTPUT REV "$(npm --version)"
python conformance.py releases/2026-12-26-cross-v1.json --result OUTPUT/alpha1.json --gate alpha1-gate
```

初回は unverified。別ディレクトリで依存と生成物を作り直し、次の形で初回出力と照合する。verified は同環境での再ビルド照合を表す。別環境での移植性や意味論の正しさまでは保証しない。

```sh
node adapter/run.mjs SECOND_ROOT SECOND_OUTPUT REV "$(npm --version)" OUTPUT
```

- alpha1.json は interpret が返す非定義行を順に記録。読みの拒否は resolve で理由と行を再確認する。診断の文面は保存しない。欠測は null、観測できた空配列は []。
- std.json は STD 付きの試験から短縮した9件の対照記録。比較時だけ本体先頭を基準に行番号を合わせる。unsupported 同士の一致は値の等価性を示さない。
- alpha2.json と core0.2.json はゲート外の観測資料。alpha2 の read.display は読みに関する参考表示。core0.2 の evaluateProgram は定義行も返すため、対象4件のうち C1-subject だけ先頭の定義行を除外する。観測結果を期待値に転用しない。
