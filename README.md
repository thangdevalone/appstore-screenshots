# App Store screenshots

[English](README.en.md) · [Tải bản mới](https://github.com/thangdevalone/appstore-screenshots/releases/latest) · [Cấu hình mẫu](examples/assets.example.json)

Dựng ảnh dọc cho App Store và Google Play từ ảnh chụp thật của ứng dụng. Chế độ auto chọn bố cục và nền theo nội dung, màu và độ chi tiết của app. Renderer chạy cục bộ bằng Pillow và NumPy.

**30 bố cục · 56 PNG trong suốt · Xuất từng ảnh theo ngôn ngữ và thiết bị**

[Thử mẫu 5 ảnh](examples/duet.example.json) · [Xem thư viện hình](docs/props.png) · [Hướng dẫn cho agent](SKILL.md)

## Dùng với agent

Cài nhanh cho Codex và Gemini CLI bằng Git

```bash
git clone https://github.com/thangdevalone/appstore-screenshots.git "$HOME/.agents/skills/appstore-screenshots"
```

Hoặc tải [gói skill](https://github.com/thangdevalone/appstore-screenshots/releases/latest/download/appstore-screenshots.zip) hay [gói plugin](https://github.com/thangdevalone/appstore-screenshots/releases/latest/download/appstore-screenshots-plugin.zip).

Giải nén gói skill sao cho đường dẫn kết thúc bằng `appstore-screenshots/SKILL.md`. Chỉ cài một lần nếu nhiều agent dùng chung thư mục.

| Agent | Thư mục hoặc định dạng |
|---|---|
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills/` |
| [Gemini CLI](https://geminicli.com/docs/cli/using-agent-skills/) | `~/.agents/skills/` hoặc `~/.gemini/skills/` |
| [Antigravity](https://antigravity.google/docs/skills/) | `.agents/skills/` ở gốc dự án |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` |
| [ChatGPT](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt) | Gói plugin ZIP riêng qua Plugins → Add ZIP file nếu tài khoản hỗ trợ |

Đọc skill và chạy được renderer là hai khả năng riêng. Phiên làm việc cần hỗ trợ Python, file ảnh và thư viện. Phiên chat từ xa không tự truy cập simulator trên máy. Với giao diện chat thiếu công cụ, dùng hướng dẫn và chạy CLI trong dự án. Tên model không quyết định quyền chạy script.

> Làm ảnh App Store tiếng Việt cho app này. Dùng ảnh gốc trong shots, chọn ba tác vụ chính và cho tôi xem preview iPhone.

## Chạy bằng dòng lệnh

Cần Python 3.9+ và venv. Lần đầu có thể cần mạng để cài thư viện. macOS có sẵn các font dùng trong preset. Trên hệ điều hành khác, kiểm tra dấu tiếng Việt và chỉ định font phù hợp nếu cần. Chụp iOS cần Xcode Simulator, Android cần adb.

Từ thư mục skill, chuẩn bị hai ảnh dọc `shots/iphone/vi/01-home.png` và `shots/iphone/vi/02-reminder.png`. Chỉnh tên màn và tiêu đề theo app thật trong bản sao cấu hình.

```bash
PY=$(bash scripts/setup.sh)
cp -n examples/screens.example.json screens.json
"$PY" scripts/render.py screens.json
```

Xem `out/preview-vi-6.9.png` và các PNG trong `out/vi/6.9/`. Dùng thư mục đầu ra riêng khi đổi bộ ảnh. Xem [hướng dẫn](SKILL.md) để chụp, đổi thiết bị và ngôn ngữ.

## Dựng 5 ảnh từ 3 màn hình

Dùng [mẫu duet](examples/duet.example.json) khi muốn hai điện thoại lớn trải qua các cặp ảnh 1–2 và 4–5. Tấm 3 dành cho một tính năng riêng. Đặt ba ảnh chụp iPhone dọc vào `shots/iphone/vi/` với tên `home.png`, `photo.png` và `map.png`. Từ thư mục gốc, chạy các lệnh sau.

```bash
PY=$(bash scripts/setup.sh)
cp -n examples/duet.example.json duet.json
"$PY" scripts/render.py duet.json
```

Đổi chữ và màu theo app. Giữ 5 mục trong `screens`. Mục 1 và 2 cùng dùng ảnh đầu, mục 4 và 5 cùng dùng ảnh cuối. Renderer lấy giao diện từ mục 1, 3 và 5. Nếu cần 5 màn hình khác nhau, chọn `upright` và đặt 5 đường dẫn riêng.

Xem `out-duet/preview-vi-6.9.png` và từng ảnh trong `out-duet/vi/6.9/`. Kiểm tra đường cắt qua chữ, khuôn mặt và nút quan trọng. Chỉ tải lên 5 PNG riêng theo thứ tự 01–05.

## Chọn bố cục nối ảnh

Đặt `"style": "spread"` rồi chọn `styleOverrides.spread.variant`. Bật `"previewGaps": true` ở cấp ngoài cùng để xem khoảng cách khi cuộn. Khe này chỉ xuất hiện trong bản xem trước. Chế độ nối ảnh áp dụng cho điện thoại có chiều cao từ 2,12 lần chiều rộng. Máy tính bảng và ảnh thấp hơn dùng bố cục riêng từng tấm.

| Biến thể | Cách đặt điện thoại |
|---|---|
| `upright` | Cùng đứng thẳng, tiêu đề ở trên, lề đều |
| `parallel` | Cùng nghiêng, viền tràn nhẹ qua mép |
| `split` | Tâm mỗi máy nằm trên đường cắt, máy cuối thu nhỏ |
| `bridge` | Máy nghiêng và máy đứng đi theo cặp |
| `skyline` | Bố cục theo cặp với nền toàn cảnh |
| `duet` | Ba máy trên đúng năm tấm, tiêu đề giữa nằm dưới |

## 36 vật thể đất sét mờ và 20 cụm minh họa 3D

![Thư viện minh họa 3D và vật thể mờ](docs/props.png)

Thư viện gồm PNG nền trong suốt do AI tạo, chia thành 11 nhóm. Chạy `"$PY" scripts/props.py --export out/png` để tách từng món, thêm `--family scene` để chỉ lấy 20 cụm theo ngành. Xem [danh mục](assets/props/catalog.json).

Với `spread`, đặt `"industry": "shopping"` ở cấp cấu hình để chọn `market.shopping` cho ảnh đầu. Các bố cục khác cần thêm `"asset": "auto"`. Đổi hình riêng cho từng màn bằng `"asset": "studio.education"` hoặc tắt bằng `"asset": false`. Tên ngành là phần sau dấu chấm. Khi đã chọn ngành, các màn sau chỉ có hình nếu chỉ định riêng.

## Nhập nét vẽ riêng

Chạy `"$PY" scripts/import_lines.py /path/to/Lines.svg` sau bước cài đặt. Hỗ trợ SVG phẳng với các path tuyệt đối M và C, không có transform. Trình nhập nhóm các đường gần nhau, dùng `--gap 45` để điều chỉnh khoảng cách. Xem `assets/local-lines/preview.png` rồi đặt `"line": "line-01"` cùng cấp với id của màn trong spread thường. Dùng một nét dẫn mắt khi cần. Để điều chỉnh riêng ở bố cục thường, dùng `style.decor` với `{"type":"line","name":"line-01","color":"#204770","x":0.85,"y":0.32,"size":0.18}`. Các nét do bạn nhập chỉ lưu trên máy và không được đóng gói.

## Chọn vật thể cho từng màn

Mở [mẫu dùng asset](examples/assets.example.json). Dùng `"asset": "clay.wallet"` cùng cấp với id của màn hiển thị ví. Với `spread`, nếu bỏ trường này, skill chọn vật thể mờ từ bộ clay theo chủ đề trên các tấm thứ 1, 3, 5… Mặc định không thêm mũi tên và chấm trang trí. Dùng `"asset": false` để tắt chọn từ thư viện. Với bố cục thường, có thể đặt chính xác vị trí bằng `style.decor`, ví dụ `[{"type":"asset","name":"trip.camera","x":0.09,"y":0.52,"size":0.15}]`.

```bash
"$PY" scripts/props.py --list
"$PY" scripts/props.py --out out/catalog.png
"$PY" scripts/render.py --help
```

Để thử mẫu 3D với cùng hai ảnh đã chuẩn bị, sao chép `examples/assets.example.json` thành `assets-demo.json` ở gốc dự án rồi chạy `"$PY" scripts/render.py assets-demo.json`. Xem PNG riêng ở `out-assets/vi/6.9/`. Chỉ tải từng PNG theo thứ tự, giữ preview bên ngoài bộ ảnh gửi store.

Nếu báo thiếu ảnh, kiểm tra đường dẫn tính từ tệp JSON, mã ngôn ngữ và loại máy. Nếu báo sai tỉ lệ, chụp lại đúng thiết bị. Nếu tiêu đề tràn, rút gọn chữ hoặc chỉnh cỡ. Duyệt cả khoảng cách chữ và đường cắt trên từng tấm.

## Nền theo app

Khi bỏ `style` hoặc đặt `auto`, renderer phân loại bằng từ khoá tiếng Việt và Anh từ `category`, `topic`, tiêu đề, phụ đề và id. Chủ đề phổ biến quyết định kiểu chung. Chủ đề riêng điều chỉnh hoạ tiết. Nếu chưa nhận diện được, đường cong nền lấy thông số từ tương phản của tám vùng trên ảnh. Ảnh nhiều chi tiết được giảm độ đậm của hoạ tiết.

Ưu tiên đặt `brand.primary` và `brand.secondary` từ theme của app. Khi thiếu primary, renderer ước lượng từ các vùng màu phẳng lặp lại trên nhiều ảnh. Ảnh chụp có nhiều hình sản phẩm có thể làm sai kết quả. Kiểm tra preview và chỉnh `brand` nếu cần.

- Dùng `style` theo tên để chọn bố cục và vẫn nhận màu app. Dùng `adaptive: false` với tên preset để giữ bảng màu gốc. File style riêng dạng JSON giữ nguyên thiết kế.
- Chạy `"$PY" scripts/gallery.py screens.json` để so sánh 30 preset tại `out/gallery/`. Thêm `--styles signal,spread,clean` để thử nhanh. Gallery bỏ các ghi đè bố cục và dùng màn đầu, riêng spread dựng hai màn.
- Học tập và giọng nói có `signal`, `notebook`, `journal`. Tài chính, lịch và kết nối có `ledger`, `calendar`, `orbit`. Hoạt động và sức khoẻ có `sprint`, `trail`, `dawn`, `ripple`. Ảnh và sáng tạo có `cinema`, `gallery`, `studio`, `postcard`. Các tác vụ khác có `market`, `bloom`, `arcade`, `confetti`.

## Ảnh nối tiếp

Dùng [cấu hình spread](examples/spread.example.json) để dựng toàn bộ dãy điện thoại dọc trên một nền liên tục, rồi cắt thành từng PNG theo kích thước store. Dùng `styleOverrides.spread.variant = "upright"` để căn thẳng cả dãy với lề rộng và tiêu đề cùng phía trên. Đặt `styleOverrides.spread.variant` thành `bridge` để máy đầu mỗi cặp nghiêng qua đường cắt, máy kế và máy lẻ cuối đứng thẳng. Giữ đúng thứ tự trong `screens` khi tải lên. Cả bộ dùng màu từ `styleOverrides.spread`. Chọn `sticker` là `chat` hoặc `heart`. Muốn bật thêm mũi tên và hình nổi tự vẽ, đặt `styleOverrides.spread.ornaments` thành `true`. Xem [hướng dẫn](SKILL.md) về cỡ hỗ trợ và cách kiểm tra đường nối.

### Ảnh nền và vật thể riêng

Với `"style": "spread"`, đặt `"variant": "skyline"` trong `styleOverrides.spread` để phóng lớn máy và cho phép cắt viền. Trường `backdrop` trong cùng nhóm nhận đường dẫn panorama tính từ cấu hình. Ảnh được căn giữa và cắt theo tỉ lệ tổng chiều rộng cả dãy trên chiều cao một ảnh. Kiểm tra độ tương phản của chữ với ảnh nền.

Ví dụ một vật thể trong `screens[].style.spread.prop`

```json
{"file": "assets/headphones.png", "x": 0.85, "y": 1.52, "width": 0.26, "angle": -15}
```

Tâm x và y tính từ góc trên trái của tấm, cả hai theo đơn vị chiều rộng tấm. Width giới hạn cạnh dài và angle tính bằng độ. Có thể chọn một vùng trong tệp bằng `box` gồm các toạ độ pixel trái, trên, phải, dưới. Dùng PNG trong suốt. Tệp nền và vật thể do từng dự án cung cấp.

## Tuỳ chỉnh và kiểm thử

- 30 preset trong [styles](styles). Mặc định là `auto`. Có thể chỉnh màu và cỡ chữ bằng `styleOverrides`.
- `scripts/sim.sh` hỗ trợ chụp simulator. `scripts/custom_frame.py` thay ảnh màn hình trong khung riêng. `scripts/import_templates.py` nhập mẫu PNG riêng, cần cài thêm `"$PY" -m pip install -r requirements-import.txt`.
- `"$PY" scripts/selftest.py` kiểm tra 30 preset trên 5 cỡ đại diện bằng dữ liệu giả chỉ phục vụ kiểm thử. `"$PY" scripts/test_layout.py` kiểm tra chữ và khoảng cách. Duyệt thủ công từng PNG trước khi sử dụng.

## Quyền sử dụng

Gói này không chứa ảnh chụp ứng dụng, font chữ hệ thống hay bộ template thương mại. Font icon và bảng mã Lucide đi kèm [thông báo ISC và MIT cho phần kế thừa từ Feather](assets/icons/LICENSE-lucide.txt). Giữ thông báo này khi phân phối các tệp đó. Xem [giấy phép Lucide](https://lucide.dev/license).

Người dùng tự cung cấp ảnh, font và thiết kế có quyền sử dụng. Giấy phép icon chỉ áp dụng cho thành phần tương ứng. Tác giả chưa cấp giấy phép nguồn mở cho mã riêng hoặc vật thể trang trí.

## Đóng gói

Chạy `python3 scripts/package_skill.py` để tạo ZIP skill và plugin trong `dist/`. Kiểm tra các file JSON trong styles và quyền sử dụng trước khi phát hành. Lệnh này không đưa thư mục ảnh chụp, preview hoặc lịch sử Git vào ZIP.
