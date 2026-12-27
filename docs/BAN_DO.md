# Bản đồ 5 chương trình

Trang này cho thấy 5 chương trình nối với nhau và với dữ liệu ra sao. Quay lại [README](../README.md).

CardDemo, phần mềm mẫu mà LegacyLens đọc, có 44 chương trình. Dự án này giữ 5 chương trình cho dễ xem và dễ giải thích: đó là 5
chương trình có đáp án do tôi đối chiếu với code, và có [tài liệu thiết kế mẫu](generated).

## Bản đồ được nối thế nào

Mỗi khi một dòng code nhắc tới một thứ khác, chương trình vẽ một mũi tên giữa hai bên. Bước này không dùng AI.

![Năm dòng code COBOL và năm mũi tên được vẽ ra từ chúng](img/ban_do.png)

## Bản đồ

```mermaid
flowchart LR
    subgraph MH["Người dùng thao tác trên màn hình"]
        COSGN00C["COSGN00C<br/>đăng nhập"] --> COMEN01C["COMEN01C<br/>menu chính"]
        COMEN01C -.-> COTRN02C["COTRN02C<br/>thêm giao dịch"]
        COMEN01C -.-> COBIL00C["COBIL00C<br/>trả hóa đơn"]
    end
    subgraph DL["Dữ liệu dùng chung"]
        GD[("Giao dịch")]
        TK[("Tài khoản")]
        SD[("Số dư<br/>theo loại")]
    end
    subgraph LO["Tự động chạy theo lịch"]
        CBTRN02C["CBTRN02C<br/>duyệt và ghi sổ<br/>giao dịch"]
        CBACT04C["CBACT04C<br/>tính lãi"]
    end
    COTRN02C <--> GD
    COBIL00C <--> GD
    COBIL00C <--> TK
    CBTRN02C --> GD
    TK <--> CBTRN02C
    TK <--> CBACT04C
    SD <--> CBTRN02C
    SD --> CBACT04C

    classDef ct fill:#ddf4ff,stroke:#0969da,color:#0a3069
    classDef ngoai fill:#ffffff,stroke:#59636e,color:#1f2328
    classDef file fill:#fff8c5,stroke:#9a6700,color:#4d2d00
    classDef nhom fill:#f6f8fa,stroke:#d1d9e0,color:#1f2328
    class COSGN00C,COTRN02C,COBIL00C,CBTRN02C,CBACT04C ct
    class COMEN01C ngoai
    class GD,TK,SD file
    class MH,DL,LO nhom
```

- **Ô xanh** là 5 chương trình mà LegacyLens đọc, **ô trắng** là menu nằm giữa, không nằm trong 5 chương trình, **hình trụ vàng** là dữ liệu.
- Mũi tên từ dữ liệu tới chương trình là **đọc**, chiều ngược lại là **ghi**, hai đầu là cả hai. Mũi tên giữa hai chương trình là **mở hoặc gọi**.
- **Nét đứt** là đường thêm tay sau khi đọc code. Menu là nơi mở hai màn hình này, nhưng LegacyLens không đọc file của menu. Danh sách màn hình
  nằm trong [COMEN02Y](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COMEN02Y.cpy).
- Sơ đồ chỉ giữ ba dữ liệu mà chương trình này ghi, chương trình khác đọc. Dữ liệu còn lại, lịch chạy và đường quay về menu nằm trong bảng bên dưới.

Đọc từ trái sang: người dùng đăng nhập, vào menu, rồi thêm giao dịch hoặc trả hóa đơn. Ở phía bên kia, hai chương trình
chạy tự động để ghi sổ giao dịch và tính lãi. Hai phía không gọi nhau, chúng gặp nhau ở dữ liệu tài khoản và giao dịch.

## Bảng tra

Bấm vào một tên ở bốn cột cuối để mở đúng dòng code tạo ra đường nối đó. Dấu \* là đường thêm tay.

| Chương trình | Làm gì | Được mở hoặc chạy bởi | Mở hoặc gọi | Đọc | Ghi |
| --- | --- | --- | --- | --- | --- |
| [COSGN00C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COSGN00C.cbl) | đăng nhập | [COTRN02C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L508), [COBIL00C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L281), khi thoát ra | [COADM01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COSGN00C.cbl#L231), [COMEN01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COSGN00C.cbl#L236) | [Người dùng](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COSGN00C.cbl#L211) | – |
| [COTRN02C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl) | thêm giao dịch | [COMEN01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COMEN02Y.cpy#L71) \* | [CSUTLDTC](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L393), [COMEN01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L508), [COSGN00C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L508) | [Giao dịch](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L644), [Nối thẻ với tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L611) | [Giao dịch](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COTRN02C.cbl#L713) |
| [COBIL00C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl) | thanh toán hóa đơn | [COMEN01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cpy/COMEN02Y.cpy#L83) \* | [COMEN01C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L281), [COSGN00C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L281) | [Giao dịch](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L443), [Nối thẻ với tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L410), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L345) | [Giao dịch](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L512), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/COBIL00C.cbl#L379) |
| [CBTRN02C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl) | duyệt và ghi sổ giao dịch | [job POSTTRAN](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/jcl/POSTTRAN.jcl#L23) | – | [Giao dịch trong ngày](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L238), [Nối thẻ với tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L275), [Số dư theo loại](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L329), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L311) | [Giao dịch](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L256), [Giao dịch bị từ chối](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L293), [Số dư theo loại](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L329), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBTRN02C.cbl#L311) |
| [CBACT04C](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl) | tính lãi | [job INTCALC](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/jcl/INTCALC.jcl#L22) | – | [Lãi suất theo nhóm](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L272), [Nối thẻ với tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L254), [Số dư theo loại](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L236), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L291) | [Giao dịch tiền lãi](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L309), [Tài khoản](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/cbl/CBACT04C.cbl#L291) |

Cùng một dữ liệu có thể mang hai tên trong code. Ví dụ file tài khoản là `ACCTDAT` với màn hình, còn với phần chạy tự động là
`ACCTDATA.VSAM.KSDS`. Sơ đồ gộp hai tên theo [định nghĩa file của hệ thống](https://github.com/aws-samples/aws-mainframe-modernization-carddemo/blob/59cc6c2fd7ebd7ef7925cad552a01a4b8b6e4d5e/app/csd/CARDDEMO.CSD); công cụ thì chưa tự gộp được.
