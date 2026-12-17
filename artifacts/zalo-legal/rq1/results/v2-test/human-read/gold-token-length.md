# Độ dài điều có nhãn của 50 câu `aiteam` trượt (17/12/2026)

Kernel [anquocc/rq1-fulltext-review](https://www.kaggle.com/code/anquocc/rq1-fulltext-review) (v3, CPU, public), script [`../../../fulltext_review.py`](../../../fulltext_review.py). Cùng 50 câu, cùng thứ tự, seed 42 và qrels như [`../failures-aiteam.md`](../failures-aiteam.md) (script kiểm khớp ID và thứ tự). Đếm token bằng tokenizer AITeamVN/Vietnamese_Embedding (rev `dea33aa`), không tính token đặc biệt, trên đúng văn bản điều như khi đánh chỉ mục (tiêu đề + nội dung). Chỉ đếm, không chạy lại truy hồi, không đổi số nào.

- 53 cặp câu–điều đúng; **29/53 điều dài hơn 510 token**, rơi vào **29/50 câu** (19 trong đó là Nghị định 100/2019).
- Điều này chỉ cho thấy điều đúng **bị cắt** khi model đọc 512 token. Nó **chưa chứng minh** phần trả lời câu hỏi nằm sau token 512; câu "25/50 lỗi vì nội dung sau token 512" trong rq1/README.md cần người đọc xác nhận vị trí đoạn trả lời (xem [README.md](README.md)).

| query_id | điều đúng | token | > 510 |
|---|---|---:|---|
| 060043a22a715431fe31079853bf546b | 50/2019/nđ-cp+28 | 192 |  |
| 0756ed4bcff506bf99f9fabbd0532727 | 100/2019/nđ-cp+6 | 3308 | có |
| 0cf099d969541a40ebe20325e5f6b5a2 | 54/2019/nđ-cp+10 | 75 |  |
| 0de258fdab4ae11aa346f0bf812f96e6 | 100/2019/nđ-cp+15 | 1709 | có |
| 10b1802100bdee2e13f68c93d9048f04 | 100/2019/nđ-cp+15 | 1709 | có |
| 18d80921443cd0d5544d755b4bce4e24 | 109/2016/nđ-cp+16 | 425 |  |
| 18d80921443cd0d5544d755b4bce4e24 | 21/2020/tt-byt+2 | 462 |  |
| 1b1ca3b5877c836df026df428b7784d3 | 03/2021/tt-bgdđt+11 | 568 | có |
| 240743c398266247fb8236280e1fdcf5 | 16/2020/nđ-cp+24 | 511 | có |
| 2622f843e9dd0275abd18c2b1d011ecf | 18/2015/nđ-cp+16 | 573 | có |
| 2622f843e9dd0275abd18c2b1d011ecf | 18/2015/nđ-cp+17 | 345 |  |
| 2f1f794e57666c3f55bb369163a406fc | 146/2018/nđ-cp+27 | 1833 | có |
| 3dc7f622e2ffc0f9cfc3ff44268abf8a | 24/2018/tt-btnmt+17 | 141 |  |
| 4173e3757169f9847044358d08f47102 | 08/2019/tt-blđtbxh+38 | 167 |  |
| 460023e79a17c9211210281670e1b834 | 25/2019/tt-bnnptnt+16 | 428 |  |
| 460023e79a17c9211210281670e1b834 | 30/2017/nđ-cp+19 | 480 |  |
| 52d6f01dd8ef15b16db17f204f9a1d5c | 91/2015/qh13+328 | 199 |  |
| 5817f5e20b6dbdec263e6510491e3e5b | 100/2019/nđ-cp+15 | 1709 | có |
| 5c8f59ea669ab69b33f6e291047ebadc | 32/2016/qđ-ttg+5 | 423 |  |
| 5fb3aed45c63cb25039c1383c6ce1e6d | 82/2018/nđ-cp+2 | 1401 | có |
| 65c99adc82d7f5eb1ab16272897657cc | 100/2019/nđ-cp+15 | 1709 | có |
| 698e72e49d216c44738aeaba47fb066a | 56/2011/nđ-cp+3 | 590 | có |
| 725b15c1932f2cc6177a77b5c7f6c6ac | 100/2019/nđ-cp+15 | 1709 | có |
| 7488baac4688cbcf600c1bd98ce1d447 | 100/2019/nđ-cp+6 | 3308 | có |
| 76dfb5311239aa587100821676e47309 | 167/2013/nđ-cp+33 | 257 |  |
| 785ae3da85d7a085ce41f71c121a9e85 | 121/2020/tt-btc+11 | 1010 | có |
| 808d9b40858bba05be7a191b182be2ef | 47/2014/qh13+33 | 286 |  |
| 86af015edac51aced5689fbe0bd45e08 | 11/2017/tt-btnmt+10 | 386 |  |
| 8ee1edadeca5608a9983ba0934302766 | 100/2019/nđ-cp+15 | 1709 | có |
| 915c522bf6ffe2d21e4bf9f4110c8596 | 41/2014/ttlt-byt-btc+1 | 2320 | có |
| 92f4ac140a7c4ba4dcb62d71a3aa54ff | 41/2019/qh14+66 | 205 |  |
| 966a6b7a825cebc044573995d43ccde8 | 100/2019/nđ-cp+15 | 1709 | có |
| 9a6236defce2934e46a85e5d4c0e663b | 63/2014/nđ-cp+77 | 523 | có |
| a7aca009345c3084ed81abecf8cc58ac | 100/2019/nđ-cp+15 | 1709 | có |
| a9bb8ae8a0ae7916f0546dd73c87fcb8 | 43/2020/nđ-cp+3 | 208 |  |
| aaeebe0ae58f4ef897c174d16da04c18 | 100/2019/nđ-cp+15 | 1709 | có |
| ae058cbd81e77265e57e4d55472b1503 | 100/2019/nđ-cp+6 | 3308 | có |
| b99998cd09993202d452be4372167247 | 41/2019/qh14+133 | 81 |  |
| c3284385fd89fca1a2083d4b4c30787f | 155/2020/nđ-cp+174 | 376 |  |
| c3f3bcc9b585b7aded2091c0683c3de8 | 100/2019/nđ-cp+15 | 1709 | có |
| c72dad7ee73c5328801ce20b15a462f3 | 100/2019/nđ-cp+6 | 3308 | có |
| ccd31dd10bca45a36f58e79dc606f14a | 119/2018/nđ-cp+35 | 221 |  |
| d6e0c0d173c29804a3f36f20186f5690 | 39/2009/qh12+2 | 26 |  |
| d739d788d6fbfacabef986d2e5989c56 | 63/2019/nđ-cp+33 | 130 |  |
| d8a960e94775057ad9c37f35f6113fca | 100/2019/nđ-cp+5 | 4150 | có |
| dd6f0953caa09022f6061dd3fcdfd799 | 100/2019/nđ-cp+15 | 1709 | có |
| e064b447a41bd3e7d6acb4773e10c814 | 100/2019/nđ-cp+15 | 1709 | có |
| f147660a336d7af72b7e4f73d75d9cb7 | 100/2019/nđ-cp+15 | 1709 | có |
| f4776844d044439444bc60a393c7369b | 91/2015/qh13+124 | 110 |  |
| f6568a26caeec47fb96f58ec77f49f90 | 100/2019/nđ-cp+15 | 1709 | có |
| f781aba8f899d9e55def28224dd1bc9b | 28/2017/nđ-cp+2 | 4771 | có |
| f8a5b37d92700903f34f674499388742 | 15/2020/qđ-ttg+4 | 199 |  |
| ffadfabd1756d4b59cdeab1d2d596188 | 167/2013/nđ-cp+25 | 145 |  |
