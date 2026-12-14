<div align="center">
  <img src="custom_components/enhikari_denki/brand/icon.png" alt="enひかり電気 for Home Assistant" width="120" />

# enひかり電気 for Home Assistant

enひかり電気の毎月の使用量と料金を、Home Assistant に取り込むカスタム統合です。

[![CI](https://github.com/fa0311/ha_enhikari_denki/actions/workflows/ci.yml/badge.svg)](https://github.com/fa0311/ha_enhikari_denki/actions/workflows/ci.yml)
[![HACS](https://img.shields.io/badge/HACS-Custom-41BDF5?logo=homeassistantcommunitystore&logoColor=white)](https://hacs.xyz/)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)

</div>

---

## ✨ Overview

enひかり電気の「ご利用明細確認」ページにログインし、月別の明細を取得します。
取得した明細は Home Assistant の長期統計に保存されるので、サイト側の表示期間(過去24ヶ月)を過ぎた分も手元に残ります。

> [!NOTE]
> 非公式の統合です。株式会社縁人および enひかり とは関係ありません。
> ページの構造が変わると動かなくなることがあります。

---

## 🌟 Features

- **📊 月別の使用量と料金を長期統計に保存**(過去分もさかのぼって取り込み)
- **⚡ エネルギーダッシュボードに追加可能**
- **🧾 最新の明細をセンサーで確認**
- **🔐 UI からログイン設定**(パスワード変更時は再認証を案内)
- **🩺 診断情報のダウンロード**(お客様IDとパスワードは伏せ字)

---

## 📦 Installation

### HACS

1. HACS を開き、右上のメニューから **カスタムリポジトリ** を選びます。
2. `https://github.com/fa0311/ha_enhikari_denki` を、種類 **Integration** で追加します。
3. **enひかり電気** をダウンロードし、Home Assistant を再起動します。

### 手動

`custom_components/enhikari_denki` を Home Assistant の `config/custom_components/` にコピーして再起動します。

---

## ⚙️ Setup

1. **設定 → デバイスとサービス → 統合を追加** から **enひかり電気** を選びます。
2. 「ご利用明細確認」ページの **お客様ID** と **パスワード** を入力します。

[![統合を追加](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=enhikari_denki)

---

## 📈 Statistics

次の2つが長期統計として保存されます。`<id>` はお客様IDを小文字にしたものです。

| 統計ID | 内容 | 単位 |
| --- | --- | --- |
| `enhikari_denki:<id>_energy_consumption` | 月間使用量 | kWh |
| `enhikari_denki:<id>_energy_cost` | 月間料金合計(税込) | JPY |

- **統計グラフカード** で期間を「月」にすると、月別の棒グラフになります。
- **エネルギーダッシュボード** では、グリッド消費量に使用量の統計を、費用に料金の統計を指定できます。

各月の値は、その月の1日0時(日本時間)に記録されます。
取得できるのは月別の値だけなので、日別や時間別のグラフでは月初に1ヶ月分がまとめて表示されます。

---

## 🧾 Sensors

最新の明細の内容を表します。

| センサー | 単位 |
| --- | --- |
| 最新の明細月 | 日付 |
| 月間使用量 | kWh |
| 月間料金合計 | JPY |
| 基本料 | JPY |
| ご利用料金 | JPY |
| 再エネ賦課金 | JPY |
| 政府の支援による値引き | JPY |
| 再エネ賦課金単価 | JPY/kWh |

明細は月に1回しか更新されないため、取得は12時間おきです。

---

## 🛠️ Development

ツールは [mise](https://mise.jdx.dev/) と [uv](https://docs.astral.sh/uv/) で管理しています。

```sh
mise install
uv sync
uv run ruff check
uv run ruff format --check
uv run pytest
```

---

## 📄 License

[MIT](LICENSE)
