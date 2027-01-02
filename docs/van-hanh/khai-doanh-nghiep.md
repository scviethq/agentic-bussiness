# Khai doanh nghiệp trên Studio

Từ phiên bản 0.15.0, BA khai toàn bộ doanh nghiệp ngay trên trang, từ tổ chức tới quy tắc, luồng và màn hình, không phải sửa file JSON.

Mở doanh nghiệp, ở phần **Bản thiết kế** bấm **Sửa trên trang**. Nên đi lần lượt từ trái sang phải, vì trang sau dùng những gì khai ở trang trước.

- **Tổ chức:** loại hình, giờ làm việc, cây công ty, chi nhánh, phòng ban. Bấm **Thêm bên dưới** ở đơn vị cha.
- **Phần mềm:** mỗi phần mềm công ty đang dùng là một khối, bên trong là các phân hệ chạy trên nó. Phân hệ chỉ dùng cho vài đơn vị thì chọn ở **Đơn vị dùng**.
- **Kết nối:** mỗi khối là phần mềm nào, có những vai trò nào bên trong, và từng loại số liệu (đơn bán, công nợ, tồn kho…) lấy từ đâu, hỏi trực tiếp hay giữ bản sao. Công ty dùng trường tự thêm thì điền ở **Trường riêng của công ty**. Không nhập địa chỉ hay tài khoản ở đây: quản trị của doanh nghiệp nhập trên trang của họ.
- **Dữ liệu gửi AI:** trường nào là dữ liệu cá nhân thì đổi thành mã hoặc giấu đi trước khi gửi cho AI. Trang tự gợi ý những trường có vẻ là dữ liệu cá nhân mà chưa khai; bấm **Xem và khai**, xem lại rồi lưu. **Trường không khai thì gửi nguyên**, nên hãy xử lý hết các gợi ý.
- **Vai trò:** thêm từ mẫu hoặc để trống, rồi chọn quyền ở từng phân hệ và khai các việc của vai trò đó. Có quyền ở một phần mềm thì phải chọn vai trò này tương ứng với vai trò nào trong phần mềm ấy.
- **Quy tắc:** ai duyệt đến mức nào, việc nào bị chặn, con số nào doanh nghiệp tự đổi được. Xem phần dưới.
- **Luồng:** một việc đi qua những ai, những phần mềm nào, tới đâu thì xong. Agent cũng khai ở đây. Xem phần dưới.
- **Màn hình:** mỗi vai trò thấy gì khi đăng nhập. Xem phần dưới.

Bấm **Lưu** là lưu vào bản nháp. Bản đang chạy chỉ đổi khi bấm **Phát hành**.

## Bắt đầu từ mẫu ngành

Từ phiên bản 0.17.0, lúc tạo doanh nghiệp chọn được một mẫu ở **Bắt đầu từ**. Hiện có hai mẫu:

| Mẫu | Hợp với | Có sẵn |
|---|---|---|
| Sản xuất và bán buôn | Nhóm công ty vừa sản xuất vừa bán qua đại lý | 15 vai trò, thẩm quyền chiết khấu, hạn mức nợ, giá sàn, luồng đơn bán buôn, 10 màn hình |
| Bán lẻ, chuỗi cửa hàng nhỏ | Một công ty có vài cửa hàng | Vai trò chủ và thu ngân, luồng đề nghị chi, tra tồn kho, báo cáo sáng |

Hai mẫu này rút từ bản ví dụ, chưa đối chiếu với khách thật, nên các mức tiền và cấp duyệt chỉ là gợi ý. Mẫu không có sẵn phần mềm nguồn, mã số thuế và khai báo dữ liệu cá nhân: những việc còn phải khai được liệt kê ở trang **So với mẫu**.

Trang **So với mẫu** cho biết:

- **Đã sửa khác mẫu**, **đã bỏ**, **tự thêm:** từng chỗ, giá trị ở mẫu và giá trị đang có. Bấm **Lấy lại theo mẫu** để quay về.
- **Mẫu có bản mới:** chỗ nào doanh nghiệp chưa sửa thì theo mẫu. Chỗ nào cả hai cùng đổi thì trang hỏi: giữ của doanh nghiệp, lấy theo mẫu, hoặc gộp cả hai khi hai bên sửa hai ô khác nhau. Chọn hết rồi mới bấm **Lên bản** được. Việc này chỉ đổi bản nháp.
- **Mẫu khóa:** phần này không sửa được ở trang nào. Cần khác đi thì bấm **Thôi theo mẫu**, nội dung vẫn giữ nguyên.

Doanh nghiệp đã khai từ trước cũng mở trang này để **Gắn vào để so** với một mẫu, bản nháp không đổi.

## Quy tắc và con số

Trang **Quy tắc** có ba phần.

**Con số doanh nghiệp tự đổi** là những mức mà người có quyền ở doanh nghiệp sửa được mà không cần BA phát hành lại. Nên khai **Không được dưới** và **Không được trên** để không ai đặt nhầm. Hai con số phụ thuộc nhau, ví dụ mức của trưởng phòng phải thấp hơn mức của giám đốc, thì khai ở **Hai con số phải hợp nhau**.

**Bảng quyết định** trả lời câu hỏi của một luồng, ví dụ phiếu chi này ai duyệt. Bảng xét từ trên xuống và dừng ở dòng đúng đầu tiên. Dòng cuối là "Còn lại", dùng khi không dòng nào ở trên đúng.

**Quy tắc chặn** canh một thao tác, ví dụ giữ hàng khi khách nợ quá hạn mức. Thao tác bị chặn hẳn, hoặc phải có người duyệt mới làm được. Có thể khai thêm ai được cho qua từng hồ sơ.

Cách khai một bảng quyết định hoặc quy tắc chặn:

1. Ghi tên và **Theo văn bản nào**, để sau này biết quy tắc lấy từ quy chế nào.
2. Thêm dữ liệu vào, tức những gì luồng đưa cho quy tắc. Cần số nằm trong phần mềm, như công nợ, thì chọn thêm ở phần số liệu cần tra.
3. Khai các dòng của bảng, hoặc điều kiện chặn. Ở ô giá trị có thể gõ số, hoặc chọn một con số doanh nghiệp tự đổi.
4. Bấm **Lưu**, rồi bấm **Thử**: nhập vài số và xem quy tắc trả lời gì.
5. Kết quả đúng ý thì bấm **Lưu thành kịch bản mẫu**. Mỗi lần có người sửa bản nháp, Studio chạy lại kịch bản và ghi **Đạt** hoặc **Sai** ngay dưới quy tắc.

Một chi nhánh có mức khác công ty thì bấm **Thêm mức riêng cho chi nhánh**, không sửa bảng chung.

Những điều nên biết trước:

- Thử ở đây chỉ tính trên số vừa nhập, không đọc số của doanh nghiệp và không ghi gì.
- Tên phép tính tự thêm và tên con số trả ra đang hiện không dấu sau khi lưu.
- Bảng quyết định chỉ có tác dụng khi có luồng hỏi nó. Dưới tên bảng có ghi luồng nào đang hỏi.

## Luồng nghiệp vụ

Bấm **Sửa** ở một luồng, hoặc **Thêm luồng**. Bên trái là hình, bên phải là phần khai. Trên hình, mỗi cột là một phần mềm; cột đầu là các điểm dừng giữa chừng, đường tới đó vẽ nét đứt.

- **Xem cả luồng:** tên, bắt đầu khi nào, ai hủy được, danh sách các bước theo thứ tự.
- **Sửa một bước:** bấm vào khối trên hình, hoặc vào tên bước trong danh sách.
- **Thêm bước:** mở bước đứng trước, xuống **Thêm bước ở phía sau**, chọn chèn vào đường nào và loại bước. Bước mới được nối sẵn vào giữa.
- **Đổi đường đi:** sửa ở **Sau bước này**, hoặc kéo dây từ chấm dưới của khối này sang chấm trên của khối kia. Không nối được thành vòng.
- **Xếp lại hình:** kéo khối. Việc này không tính là thay đổi cần phát hành.

Ở các ô chọn dữ liệu, trang chỉ mời những dữ liệu chắc chắn đã có khi tới bước đó. Dữ liệu ghi "có đường không qua bước này" nghĩa là có trường hợp nó bị trống, nên phải chọn cái khác hoặc sửa lại đường đi.

**Chạy thử:** nhập dữ liệu lúc bắt đầu rồi bấm **Chạy thử**. Tới bước nào cần người hoặc phần mềm trả lời thì trang hỏi bước đó, còn bảng quyết định tự trả lời. Đường đã đi tô đỏ trên hình. Bấm **Đổi** để thử một câu trả lời khác. Đi tới cuối thì lưu được thành kịch bản mẫu, và Studio chạy lại nó mỗi lần có người sửa bản nháp. Đang sửa dở thì phải lưu luồng trước rồi mới lưu được kịch bản.

**Agent** ở cuối trang: mỗi agent có hướng dẫn, những thứ được đọc, số lần gọi và số tiền tối đa. Agent không ghi được vào phần mềm. Kết quả của agent phải qua một bước **Giao việc cho người**, chọn ở **Kiểm lại kết quả của AI**, rồi bước ghi mới được dùng.

**Việc của vai trò** gắn với luồng ở trang **Vai trò**: mở việc, chọn **Chạy luồng**. Người giữ vai trò đó bắt đầu được luồng.

Những điều nên biết trước:

- Chạy thử không đọc và không ghi vào phần mềm nào, nên không cho biết phần mềm thật có trả lời như vậy hay không.
- Bảng quyết định có mức riêng của chi nhánh thì chạy thử chỉ hỏi bảng chung.
- AI đang chạy bằng model giả cho tới khi có khóa của nhà cung cấp.

## Nhờ trợ lý sửa

Nút **Trợ lý** ở góc phải trên, có ở mọi trang khai. Viết điều cần đổi bằng lời, ví dụ "nhân viên được tự duyệt chiết khấu tới 6%", hoặc dán một đoạn quy chế. Trợ lý đọc bản nháp, thử trên một bản sao, rồi đưa ra đề xuất gồm:

- từng chỗ đổi, trước và sau; phần mới thêm thì bấm **Xem nội dung** để đọc hết;
- lý do, và điều khoản nếu bạn dán tài liệu;
- lỗi mới sinh ra và kịch bản mẫu sẽ không đạt.

Bấm **Nhận** thì các chỗ đổi mới vào bản nháp. Bấm **Bỏ** thì không có gì đổi. Trợ lý không tự lưu, không tự phát hành: bản đang chạy vẫn như cũ cho tới khi bạn phát hành.

Những điều nên biết trước:

- **Chưa có khóa AI thì AI giả trả lời.** Nó chỉ hiểu câu đổi một con số có sẵn ở trang Quy tắc, đủ để tập các bước.
- Đừng ghi điện thoại, số căn cước hay email vào câu hỏi; trang sẽ từ chối gửi. Tên người thì trang không nhận ra được, nên tự bỏ đi trước khi dán tài liệu.
- Ai sửa bản nháp sau khi trợ lý đọc, kể cả kéo khối trên hình, thì đề xuất đó hết dùng được. Bấm **Hỏi lại**.
- Mỗi người chỉ thấy câu hỏi của mình.
- Mỗi câu hỏi và mỗi tháng có mức tiền tối đa. Hết mức tháng thì trợ lý nghỉ, các trang khai vẫn dùng bình thường.

## Màn hình của từng vai trò

1. Chọn **Vai trò**. Chỉ chọn được màn hình thuộc các phân hệ mà vai trò đã có quyền xem.
2. Ở **Menu**, chọn một mẫu có sẵn rồi bấm **Thêm vào menu**. Nút ↑ ↓ đổi thứ tự. Bấm **Sửa** để xếp vào nhóm hoặc giấu bớt nút.
3. Ở **Trang chủ**, chọn các khối cần thấy ngay khi đăng nhập, rồi chọn cỡ.
4. Muốn đổi cột, bộ lọc hay thêm khối thì xuống **Các màn hình** và bấm **Sửa**. Chưa có mẫu phù hợp thì bấm **Màn hình mới**. Một màn hình dùng chung cho nhiều vai trò, nên sửa ở đây là đổi cho tất cả.

**Xem trước** vẽ màn hình bằng số liệu mẫu, không phải số của doanh nghiệp. Nếu dưới hình có ghi chú số liệu nào đó chưa khai lấy ở đâu thì khi chạy thật khối đó sẽ trống: bấm **Mở trang Kết nối** để khai.

Những điều nên biết trước:

- Giấu nút chỉ làm màn hình gọn hơn. Quyền làm hay không vẫn theo trang **Vai trò**.
- Khối so khớp, biểu mẫu nhập và khối riêng: trên trang chỉ đổi được tiêu đề và cỡ, phần bên trong sửa bằng file. Biểu mẫu nhập chưa xem trước được.
- Màn hình so khớp tiền về hiện chỉ để xem, chưa có nút ghép tiền với phiếu thu. Lịch sản xuất kéo thả được, cách khai ở [Xếp lịch sản xuất](xep-lich.md).
- Mỗi màn hình thêm được nút chạy một luồng, nút hỏi AI một câu soạn sẵn, nút tải bảng tính và nút mở màn hình khác.
- Báo cáo tài chính tính số phát sinh bằng Nợ trừ Có. Nạp sổ cái từ Excel thì phải bỏ các bút toán kết chuyển cuối năm sang tài khoản 911, nếu không doanh thu và chi phí sẽ về 0. Bộ nối Odoo chưa đọc sổ cái.

## Phát hành và dùng lại bản cũ

Trước khi phát hành, danh sách khác biệt ghi rõ từng chỗ: trước là gì, sau là gì. Dùng lại một bản cũ thì phải ghi **Vì sao dùng lại**; lý do được giữ trong lịch sử phát hành.

## Khi gặp trục trặc

| Thấy gì | Làm gì |
|---|---|
| "… vừa có người khác sửa" | Chép lại phần đang gõ, bấm **Thôi**, mở lại để xem bản của họ rồi sửa tiếp |
| "… lỗi phải sửa trước khi phát hành" | Bấm vào để xem. Vẫn lưu nháp được, chỉ chưa phát hành được |
| Không thấy nút **Bỏ** ở một đơn vị | Còn đơn vị bên dưới, hoặc đó là đơn vị gốc |
| Không thấy nút **Bỏ** ở một phần mềm | Còn phân hệ bên trong, đang cấp số liệu, hoặc là phần mềm duy nhất |
| "… chỗ nên xem lại ở trang này" | Không chặn phát hành. Bấm vào để xem, ví dụ số liệu mà bộ nối chưa đọc được |
| "Bản nháp đã đổi kể từ lúc trợ lý đọc" | Bấm **Hỏi lại** ở đề xuất đó để có đề xuất mới |
| Lỗi ghi "(sửa bằng file)" | Lỗi ở phần chưa có trang sửa, như ruột của biểu mẫu nhập |
| Kịch bản của luồng ghi **Chưa chạy** | Bản nháp còn lỗi phải sửa. Sửa hết lỗi thì kịch bản tự chạy |
| Kịch bản mẫu ghi **Sai** | Quy tắc đã đổi nên trả lời khác trước. Đổi có chủ ý thì bấm **Mở**, thử lại rồi lưu lại kịch bản; không thì sửa lại quy tắc |
| Chọn mẫu vai trò mà không thấy một phân hệ | Doanh nghiệp chưa khai phân hệ đó ở trang **Phần mềm** |
| Không thấy màn hình cần thêm vào menu | Vai trò chưa có quyền xem phân hệ của màn hình đó, cấp ở trang **Vai trò** |
