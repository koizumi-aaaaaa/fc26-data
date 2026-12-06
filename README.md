# FC26 Data Exporter (v0.1-alpha)

Steam版 EA SPORTS FC 26 の監督キャリアセーブを、ゲームを起動せず読み取り専用で解析する個人用ツール。Windows + Python 3.14 を対象とし、追加パッケージ、Live Editor、常駐監視、自動起動は不要です。非公式ツールです。

## 手動実行

1. GitHubの Code → Download ZIP から取得して展開するか、Gitがあれば `git clone https://github.com/koizumi-aaaaaa/fc26-data.git`。
2. 展開したフォルダで PowerShell を開く。
3. `py -3.14 --version` で Python を確認（py がない場合は python に読み替える）。
4. ゲームで保存を完了してから対象ファイルを確認:

```powershell
Get-ChildItem "$env:LOCALAPPDATA\EA SPORTS FC 26\settings\CmMgr*" | Sort-Object LastWriteTime -Descending | Select-Object Name, LastWriteTime
```

対象のファイル名を明示する（別キャリアとの混同防止）。

```powershell
$save = "$env:LOCALAPPDATA\EA SPORTS FC 26\settings\CmMgrCここを実際のファイル名に変更"
py -3.14 fc26_export.py "$save" --out out --club-name "FC Metropolitan Brussels"
```

`out/players.csv` と `out/players.json` が生成される。JSONをChatGPTに添付するか、Google Driveの同期対象フォルダへ手動でコピーする。直接同期先を --out に指定することも可能。ファイル名は固定で、再実行すると上書きされる。過去分は別フォルダで保管する。

クラブが誤検出された場合:

```powershell
py -3.14 fc26_export.py "$save" --list-teams
py -3.14 fc26_export.py "$save" --team-id 12345 --out out
```

12345は例。実際のIDに置き換える。アカデミーはユーザーキャリアのものなので、他クラブを指定してのスカウトには使わない。

## 名前の解決

名前のゲーム内IDはセーブ内にあるが、グローバル名前辞書はゲーム本体にある。この版はゲーム本体の辞書抽出をまだ実装していない。
ローカルで確認済みの選手IDと名前の対応を `local/aliases.json` に記録できる。

```json
{"123456": "確認済みの選手名"}
```

```powershell
py -3.14 fc26_export.py "$save" --aliases local/aliases.json --out out
```

グローバル名前ID→文字列のJSONが別途用意できれば `--names local/global_names.json` で読み込める。未解決選手は ID 表示とする。個人のセーブや名前対応表は公開リポジトリに追加しない。

## 現在の機能と制限

- トップチーム・アカデミー（所属リンクとキャリアテーブルを突合）
- OVR、個別能力値、主ポジション、生年月日、身長、国籍ID、契約満了年
- 自クラブの週給、52倍の年俸換算（通貨は未確認）
- 試合ログ件数、出場分数、整数評価点の平均。シーズン通算成績とは限らない。得点・アシストは未対応。
- POTは内部処理でのみ使い、比較文を出力。生の値や未解明のフィールドは公開しない。
- PS/PS+、市場価値、選手名の自動抽出、シーズン履歴、レンタル・移籍追跡は次の実装対象。
- スキーマが合わない場合は停止する。アップデートや異なるキャリアでの完全な互換性は未保証。

解析手法の参考: https://github.com/mhirst1992/fc26-save-parser の公開フォーマット解説。外部コードは同梱せず、標準ライブラリで独自実装。元のプロジェクトのライセンス確認が済むまでコード転載はしない。

## テスト

```powershell
py -3.14 -m unittest discover -s tests -v
```

合成データの単体テスト。実際のセーブはコミットしない。開発時に実ファイルのテーブル構造・フィールド対応を照合したが、Windows/Python 3.14でのエンドツーエンド実行は未確認。
