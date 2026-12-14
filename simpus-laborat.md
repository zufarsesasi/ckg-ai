## Query 1

SELECT mpl.id, mpl.nama_parameter, mpl.satuan, mpl.tipe_input
    -> FROM master_parameter_laborat mpl ORDER BY mpl.id;

| id  | nama_parameter            | satuan    | tipe_input |
|-----|---------------------------|-----------|------------|
|   1 | Hemoglobin                | g/dL      | number     |
|   2 | Eritrosit                 | cells/mcL | number     |
|   3 | Lekosit                   | cells/mcL | number     |
|   4 | Limfosit                  | %         | number     |
|   5 | Monosit                   | %         | number     |
|   6 | Segmen                    | %         | number     |
|   7 | Hematokrit                | %         | number     |
|   8 | Trombosit                 | cells/mcL | number     |
|   9 | Laju Endapan Darah (LED)  | mm/hr     | number     |
|  10 | Golongan Darah            |           | select     |
|  11 | MCH                       | pg        | number     |
|  12 | MCV                       | fL        | number     |
|  13 | MCHC                      | g/dL      | number     |
|  14 | S. Typhi O                |           | boolean    |
|  15 | S. Typhi H                |           | boolean    |
|  16 | HIV                       |           | select     |
|  17 | HBsAg                     |           | select     |
|  18 | Sipilis                   |           | select     |
|  19 | Leptospira                |           | boolean    |
|  20 | Swab Antigen COVID-19     |           | boolean    |
|  21 | Gula Darah Sewaktu        | mg/dL     | number     |
|  22 | Gula Darah 2 JPP          | mg/dL     | number     |
|  23 | Gula Darah Puasa          | mg/dL     | number     |
|  24 | Asam Urat                 | mg/dL     | number     |
|  25 | Kolesterol Total          | mg/dL     | number     |
|  26 | Trigliserida              | mg/dL     | number     |
|  27 | SGOT (AST)                | U/L       | number     |
|  28 | SGPT (ALT)                | U/L       | number     |
|  29 | Ureum (BUN)               | mg/dL     | number     |
|  30 | Kreatinin                 | mg/dL     | number     |
|  31 | Urin - Warna              |           | text       |
|  32 | Urin - Kejernihan         |           | text       |
|  33 | Urin - pH                 |           | text       |
|  34 | Urin - Protein            |           | select     |
|  35 | Urin - Glukosa            |           | boolean    |
|  36 | Urin - Epitel             | /LPF      | number     |
|  37 | Urin - Lekosit            | /LPF      | number     |
|  38 | Urin - Eritrosit          | /LPF      | number     |
|  39 | Urin - Kristal            |           | boolean    |
|  40 | Urin - Bakteri            |           | boolean    |
|  41 | Urin - HCG                |           | text       |
|  42 | BTA / TCM                 |           | boolean    |
|  43 | Feses - Warna             |           | text       |
|  44 | Feses - Konsistensi       |           | text       |
|  45 | Feses - Telur Cacing      |           | boolean    |
|  46 | Kolesterol HDL            | mg/dl     | number     |
|  47 | Kolesterol LDL            | mg/dl     | number     |
|  48 | HBeag                     |           | boolean    |
|  49 | HDL                       | mg/dl     | number     |
|  50 | LDL                       | mg/dl     | number     |
|  51 | Ureum                     | mg/dl     | number     |
|  52 | Creatinin                 | mg/dl     | number     |
|  53 | SGOT                      | U/L       | number     |
|  54 | SGPT                      | U/L       | number     |
|  55 | Leptotek                  |           | boolean    |
|  56 | Malaria                   | u/I       | boolean    |
|  57 | Urin-Nitrit               |           | boolean    |
|  58 | Urin-Urobilinogen         | umol/L    | boolean    |
|  59 | Urin-Darah                | Ery/uL    | boolean    |
|  60 | Urin-Berat Jenis          |           | number     |
|  61 | Basofil                   | %         | number     |
|  62 | Eosinofil                 | %         | number     |
|  63 | n.batang                  | %         | number     |
|  64 | n.segmen                  | %         | number     |
|  65 | Fases-Lendir              |           | boolean    |
|  66 | Fases-Leukosit            |           | boolean    |
|  67 | Fases-Bau                 |           | text       |
|  68 | Fases-Erytrosit           |           | boolean    |
|  69 | Fases-Sisa Makanan        |           | text       |
|  70 | Fases-Amoeba              |           | boolean    |
|  71 | Fases-Kista               |           | boolean    |
|  72 | Fases-Lemak               |           | boolean    |
|  73 | Anti HCV                  |           | boolean    |
|  76 | MCHV                      | g/dL      | number     |
|  77 | Widal TYO                 |           | boolean    |
|  78 | Widal TYH                 |           | boolean    |
|  79 | Tes Kehamilan/HCG Test    |           | boolean    |
|  80 | IgM Leptosipra            |           | boolean    |
|  81 | RDT Antigen Covid19       |           | boolean    |
|  82 | NS1                       |           | boolean    |
|  83 | Urin - Berat Jenis        |           | number     |
|  84 | Urin - Nitrit             |           | boolean    |
|  85 | Urin - Glukosa            |           | boolean    |
|  86 | Urin - Keton              |           | boolean    |
|  87 | Urin - Urobilin           |           | boolean    |
|  88 | Urin - Billirubin         |           | boolean    |
|  89 | Hemoglobin - BPJS         | g/dL      | number     |
|  90 | Monosit - BPJS            | %         | number     |
|  91 | Lekosit - BPJS            | cells/mcL | number     |
|  92 | Trombosit - BPJS          | cells/mcL | number     |
|  93 | Hematokrit - BPJS         | %         | number     |
|  94 | Eritrosit - BPJS          | cells/mcL | number     |
|  95 | Gula Darah Sewaktu - BPJS | mg/dL     | number     |
|  96 | Gula Darah Puasa - BPJS   | mg/dL     | number     |
|  97 | Gula Darah 2 JPP - BPJS   | mg/dL     | number     |
|  98 | Urin - Urin Rutin         |           | text       |
|  99 | HBsAb                     |           | select     |
| 100 | Anti - HBs                | ml        | number     |

98 rows in set (0.001 sec)

MariaDB [db_simpus]> SELECT o.id_parameter_laborat, mpl.nama_parameter, o.value, o.label
    -> FROM master_parameter_laborat_option o
    -> JOIN master_parameter_laborat mpl ON mpl.id = o.id_parameter_laborat
    -> ORDER BY o.id_parameter_laborat, o.urutan, o.id;

| id_parameter_laborat | nama_parameter | value          | label          |
|----------------------|----------------|----------------|----------------|
|                   10 | Golongan Darah | A              | A              |
|                   10 | Golongan Darah | B              | B              |
|                   10 | Golongan Darah | AB             | AB             |
|                   10 | Golongan Darah | O              | O              |
|                   16 | HIV            | Reactive       | Reactive       |
|                   16 | HIV            | Non Reactive   | Non Reactive   |
|                   17 | HBsAg          | Reactive       | Reactive       |
|                   17 | HBsAg          | Non Reactive   | Non Reactive   |
|                   18 | Sipilis        | Reactive       | Reactive       |
|                   18 | Sipilis        | Non Reactive   | Non Reactive   |
|                   34 | Urin - Protein | Negatif (-)    | Negatif (-)    |
|                   34 | Urin - Protein | Positif 1 (+1) | Positif 1 (+1) |
|                   34 | Urin - Protein | Positif 2 (+2) | Positif 2 (+2) |
|                   34 | Urin - Protein | Positif 3 (+3) | Positif 3 (+3) |
|                   34 | Urin - Protein | Positif 4 (+4) | Positif 4 (+4) |
|                   99 | HBsAb          | Reactive       | Reactive       |
|                   99 | HBsAb          | Non Reactive   | Non Reactive   |

17 rows in set (0.001 sec)

## Query 2

SELECT mpl.nama_parameter, mpl.tipe_input, d.nilai, COUNT(*) AS jumlah
    -> FROM transaksi_kunjungan_laborat_detail d
    -> JOIN master_parameter_laborat mpl ON mpl.id = d.id_parameter_laborat
    -> WHERE mpl.tipe_input IN ('boolean','select')
    ->   AND d.created_at >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)
    -> GROUP BY mpl.nama_parameter, mpl.tipe_input, d.nilai
    -> ORDER BY mpl.nama_parameter, jumlah DESC;

| nama_parameter         | tipe_input | nilai                  | jumlah |
|------------------------|------------|------------------------|--------|
| Anti HCV               | boolean    | NULL                   |      1 |
| BTA / TCM              | boolean    | NULL                   |     79 |
| BTA / TCM              | boolean    | Negatif                |     13 |
| BTA / TCM              | boolean    | Positif                |      4 |
| Fases-Kista            | boolean    | NULL                   |      1 |
| Fases-Leukosit         | boolean    | NULL                   |      2 |
| Feses - Telur Cacing   | boolean    | NULL                   |      5 |
| Feses - Telur Cacing   | boolean    | Negatif                |      5 |
| Golongan Darah         | select     | O                      |   1802 |
| Golongan Darah         | select     | B                      |   1745 |
| Golongan Darah         | select     | A                      |   1140 |
| Golongan Darah         | select     | AB                     |    361 |
| Golongan Darah         | select     | NULL                   |    270 |
| Golongan Darah         | select     | B+                     |      1 |
| HBeag                  | boolean    | Negatif                |     20 |
| HBeag                  | boolean    | Positif                |      4 |
| HBeag                  | boolean    | NULL                   |      1 |
| HBsAb                  | select     | Reactive               |      9 |
| HBsAb                  | select     | Non Reactive           |      2 |
| HBsAg                  | select     | Non Reactive           |   5100 |
| HBsAg                  | select     | NULL                   |    583 |
| HBsAg                  | select     | Negatif                |    439 |
| HBsAg                  | select     | Reactive               |    147 |
| HBsAg                  | select     | Non Reactive (HBsAg)   |    127 |
| HBsAg                  | select     | Reactive (HBsAg)       |      6 |
| HBsAg                  | select     | Positif                |      5 |
| HBsAg                  | select     | 0                      |      2 |
| HIV                    | select     | Non Reactive           |   7072 |
| HIV                    | select     | Negatif                |    647 |
| HIV                    | select     | Non Reactive (HIV)     |    197 |
| HIV                    | select     | NULL                   |    114 |
| HIV                    | select     | Reactive               |     15 |
| HIV                    | select     | Positif                |      3 |
| HIV                    | select     | 0                      |      2 |
| HIV                    | select     | Reactive (HIV)         |      1 |
| IgM Leptosipra         | boolean    | Negatif                |      2 |
| IgM Leptosipra         | boolean    | NULL                   |      1 |
| Leptospira             | boolean    | Negatif                |     47 |
| Leptospira             | boolean    | NULL                   |     10 |
| Leptospira             | boolean    | Positif                |      4 |
| Leptotek               | boolean    | Negatif                |      8 |
| Malaria                | boolean    | Negatif                |     49 |
| Malaria                | boolean    | NULL                   |     17 |
| Malaria                | boolean    | Positif                |      1 |
| NS1                    | boolean    | NULL                   |      2 |
| S. Typhi H             | boolean    | Negatif                |   1864 |
| S. Typhi H             | boolean    | Positif                |   1753 |
| S. Typhi H             | boolean    | NULL                   |    108 |
| S. Typhi H             | boolean    | 1                      |      1 |
| S. Typhi O             | boolean    | Negatif                |   1968 |
| S. Typhi O             | boolean    | Positif                |   1645 |
| S. Typhi O             | boolean    | NULL                   |    102 |
| S. Typhi O             | boolean    | 1                      |      1 |
| Sipilis                | select     | Non Reactive           |   6772 |
| Sipilis                | select     | Negatif                |    625 |
| Sipilis                | select     | Non Reactive (Sipilis) |    190 |
| Sipilis                | select     | NULL                   |    163 |
| Sipilis                | select     | Reactive               |     30 |
| Sipilis                | select     | Positif                |      6 |
| Sipilis                | select     | 0                      |      2 |
| Sipilis                | select     | Reactive (Sipilis)     |      1 |
| Swab Antigen COVID-19  | boolean    | NULL                   |      1 |
| Tes Kehamilan/HCG Test | boolean    | Negatif                |     96 |
| Tes Kehamilan/HCG Test | boolean    | Positif                |     16 |
| Tes Kehamilan/HCG Test | boolean    | NULL                   |      9 |
| Urin - Bakteri         | boolean    | Negatif                |    193 |
| Urin - Bakteri         | boolean    | Positif                |     61 |
| Urin - Bakteri         | boolean    | NULL                   |     37 |
| Urin - Billirubin      | boolean    | Negatif                |      7 |
| Urin - Billirubin      | boolean    | NULL                   |      1 |
| Urin - Glukosa         | boolean    | Negatif                |   2804 |
| Urin - Glukosa         | boolean    | Positif                |     73 |
| Urin - Glukosa         | boolean    | NULL                   |     49 |
| Urin - Glukosa         | boolean    | 0                      |      2 |
| Urin - Keton           | boolean    | Negatif                |      7 |
| Urin - Kristal         | boolean    | Negatif                |    222 |
| Urin - Kristal         | boolean    | NULL                   |     69 |
| Urin - Kristal         | boolean    | Positif                |     17 |
| Urin - Nitrit          | boolean    | Negatif                |      6 |
| Urin - Protein         | select     | Negatif (-)            |   4049 |
| Urin - Protein         | select     | Positif 1 (+1)         |    541 |
| Urin - Protein         | select     | Positif 2 (+2)         |    109 |
| Urin - Protein         | select     | NULL                   |    107 |
| Urin - Protein         | select     | Positif 3 (+3)         |     16 |
| Urin - Protein         | select     | Positif 4 (+4)         |      8 |
| Urin - Protein         | select     | 0                      |      2 |
| Urin - Urobilin        | boolean    | Negatif                |      5 |
| Urin - Urobilin        | boolean    | NULL                   |      2 |
| Urin - Urobilin        | boolean    | Positif                |      1 |
| Urin-Darah             | boolean    | Negatif                |     42 |
| Urin-Darah             | boolean    | NULL                   |     10 |
| Urin-Darah             | boolean    | Positif                |      1 |
| Urin-Nitrit            | boolean    | Negatif                |     33 |
| Urin-Nitrit            | boolean    | Positif                |     24 |
| Urin-Nitrit            | boolean    | NULL                   |     23 |
| Urin-Urobilinogen      | boolean    | Positif                |     31 |
| Urin-Urobilinogen      | boolean    | NULL                   |     23 |
| Urin-Urobilinogen      | boolean    | Negatif                |     20 |
| Widal TYH              | boolean    | Positif                |    164 |
| Widal TYH              | boolean    | Negatif                |     85 |
| Widal TYH              | boolean    | NULL                   |     21 |
| Widal TYO              | boolean    | Positif                |    134 |
| Widal TYO              | boolean    | Negatif                |    116 |
| Widal TYO              | boolean    | NULL                   |     20 |

104 rows in set (0.148 sec)

## Query 3

SELECT mpl.nama_parameter, mpl.satuan AS satuan_master, d.satuan_digunakan, COUNT(*) AS jumlah
    -> FROM transaksi_kunjungan_laborat_detail d
    -> JOIN master_parameter_laborat mpl ON mpl.id = d.id_parameter_laborat
    -> WHERE d.created_at >= DATE_SUB(CURDATE(), INTERVAL 1 YEAR)
    -> GROUP BY mpl.nama_parameter, mpl.satuan, d.satuan_digunakan
    -> ORDER BY jumlah DESC;

| nama_parameter            | satuan_master | satuan_digunakan | jumlah |
|---------------------------|---------------|------------------|--------|
| Hemoglobin                | g/dL          | g/dL             |  13800 |
| Gula Darah Sewaktu        | mg/dL         | mg/dL            |  11310 |
| HIV                       |               |                  |   7937 |
| Sipilis                   |               |                  |   7626 |
| HBsAg                     |               |                  |   5826 |
| Lekosit                   | cells/mcL     | cells/mcL        |   5372 |
| Trombosit                 | cells/mcL     | cells/mcL        |   5347 |
| Hematokrit                | %             | %                |   5210 |
| Golongan Darah            |               |                  |   5049 |
| Urin - Protein            |               |                  |   4725 |
| Eritrosit                 | cells/mcL     | cells/mcL        |   4285 |
| Limfosit                  | %             | %                |   4218 |
| Monosit                   | %             | %                |   3750 |
| Segmen                    | %             | %                |   3729 |
| Gula Darah Puasa          | mg/dL         | mg/dL            |   3688 |
| S. Typhi H                |               |                  |   3618 |
| S. Typhi O                |               |                  |   3614 |
| Kolesterol Total          | mg/dL         | mg/dL            |   2903 |
| Urin - Glukosa            |               |                  |   2879 |
| MCH                       | pg            | pg               |   2425 |
| MCHC                      | g/dL          | g/dL             |   2403 |
| MCV                       | fL            | fL               |   2345 |
| Urin - HCG                |               |                  |   2169 |
| Asam Urat                 | mg/dL         | mg/dL            |   2164 |
| Urin - pH                 |               |                  |   1419 |
| Trigliserida              | mg/dL         | mg/dL            |   1349 |
| Urin - Warna              |               |                  |    710 |
| Urin - Kejernihan         |               |                  |    596 |
| HBsAg                     |               | NULL             |    583 |
| Laju Endapan Darah (LED)  | mm/hr         | NULL             |    570 |
| Kolesterol HDL            | mg/dl         | mg/dl            |    480 |
| Monosit                   | %             | NULL             |    477 |
| Kolesterol LDL            | mg/dl         | mg/dl            |    465 |
| Segmen                    | %             | NULL             |    354 |
| Hemoglobin                | g/dL          | NULL             |    304 |
| Limfosit                  | %             | NULL             |    287 |
| Golongan Darah            |               | NULL             |    270 |
| Eritrosit                 | cells/mcL     | NULL             |    270 |
| Urin - Lekosit            | /LPF          | /LPF             |    260 |
| Urin - Bakteri            |               |                  |    254 |
| Widal TYO                 |               |                  |    250 |
| Widal TYH                 |               |                  |    249 |
| Urin - Eritrosit          | /LPF          | /LPF             |    241 |
| Urin - Kristal            |               |                  |    239 |
| Gula Darah Sewaktu        | mg/dL         | NULL             |    236 |
| Urin - Epitel             | /LPF          | /LPF             |    232 |
| Lekosit                   | cells/mcL     | NULL             |    183 |
| Trombosit                 | cells/mcL     | NULL             |    182 |
| Hematokrit                | %             | NULL             |    179 |
| MCH                       | pg            | NULL             |    168 |
| Basofil                   | %             | NULL             |    166 |
| Sipilis                   |               | NULL             |    163 |
| Eosinofil                 | %             | NULL             |    161 |
| Hemoglobin - BPJS         | g/dL          | g/dL             |    145 |
| Kreatinin                 | mg/dL         | mg/dL            |    145 |
| MCHC                      | g/dL          | NULL             |    144 |
| MCV                       | fL            | NULL             |    142 |
| Gula Darah Sewaktu - BPJS | mg/dL         | mg/dL            |    142 |
| Trombosit - BPJS          | cells/mcL     | cells/mcL        |    123 |
| Hematokrit - BPJS         | %             | %                |    123 |
| Lekosit - BPJS            | cells/mcL     | cells/mcL        |    123 |
| Monosit - BPJS            | %             | %                |    122 |
| Eritrosit - BPJS          | cells/mcL     | cells/mcL        |    121 |
| Kolesterol Total          | mg/dL         | NULL             |    115 |
| HIV                       |               | NULL             |    114 |
| Tes Kehamilan/HCG Test    |               |                  |    112 |
| Ureum (BUN)               | mg/dL         | mg/dL            |    109 |
| S. Typhi H                |               | NULL             |    108 |
| Urin - Protein            |               | NULL             |    107 |
| n.batang                  | %             | NULL             |    106 |
| S. Typhi O                |               | NULL             |    102 |
| Trigliserida              | mg/dL         | NULL             |     81 |
| BTA / TCM                 |               | NULL             |     79 |
| Urin - HCG                |               | NULL             |     77 |
| Kolesterol LDL            | mg/dl         | NULL             |     71 |
| Urin - Kristal            |               | NULL             |     69 |
| Urin-Berat Jenis          |               |                  |     68 |
| Gula Darah 2 JPP          | mg/dL         | mg/dL            |     68 |
| Kolesterol HDL            | mg/dl         | NULL             |     63 |
| Urin - Lekosit            | /LPF          | NULL             |     58 |
| Urin-Nitrit               |               |                  |     57 |
| Asam Urat                 | mg/dL         | NULL             |     53 |
| Urin-Urobilinogen         | umol/L        | umol/L           |     51 |
| Leptospira                |               |                  |     51 |
| LDL                       | mg/dl         | mg/dl            |     50 |
| Malaria                   | u/I           | u/I              |     50 |
| Urin - Glukosa            |               | NULL             |     49 |
| Urin - Eritrosit          | /LPF          | NULL             |     48 |
| Urin - Epitel             | /LPF          | NULL             |     47 |
| HDL                       | mg/dl         | mg/dl            |     47 |
| Urin-Darah                | Ery/uL        | Ery/uL           |     43 |
| SGOT (AST)                | U/L           | U/L              |     39 |
| SGPT (ALT)                | U/L           | U/L              |     38 |
| Urin - Bakteri            |               | NULL             |     37 |
| Gula Darah Puasa          | mg/dL         | NULL             |     34 |
| Urin - pH                 |               | NULL             |     28 |
| HBeag                     |               |                  |     24 |
| Urin-Nitrit               |               | NULL             |     23 |
| Urin-Berat Jenis          |               | NULL             |     23 |
| Urin-Urobilinogen         | umol/L        | NULL             |     23 |
| Urin - Kejernihan         |               | NULL             |     22 |
| Widal TYH                 |               | NULL             |     21 |
| Widal TYO                 |               | NULL             |     20 |
| Urin - Warna              |               | NULL             |     18 |
| BTA / TCM                 |               |                  |     17 |
| Creatinin                 | mg/dl         | mg/dl            |     17 |
| Malaria                   | u/I           | NULL             |     17 |
| Ureum                     | mg/dl         | mg/dl            |     16 |
| Laju Endapan Darah (LED)  | mm/hr         | mm/hr            |     14 |
| HBsAb                     |               |                  |     11 |
| Urin - Berat Jenis        |               |                  |     11 |
| Ureum (BUN)               | mg/dL         | NULL             |     11 |
| n.segmen                  | %             | %                |     11 |
| Gula Darah 2 JPP          | mg/dL         | NULL             |     11 |
| Urin-Darah                | Ery/uL        | NULL             |     10 |
| Leptospira                |               | NULL             |     10 |
| Tes Kehamilan/HCG Test    |               | NULL             |      9 |
| Leptotek                  |               |                  |      8 |
| Urin - Keton              |               |                  |      7 |
| Eritrosit - BPJS          | cells/mcL     | NULL             |      7 |
| Trombosit - BPJS          | cells/mcL     | NULL             |      7 |
| Monosit - BPJS            | %             | NULL             |      7 |
| Urin - Billirubin         |               |                  |      7 |
| Hematokrit - BPJS         | %             | NULL             |      7 |
| Gula Darah Puasa - BPJS   | mg/dL         | mg/dL            |      7 |
| Eosinofil                 | %             | %                |      7 |
| Lekosit - BPJS            | cells/mcL     | NULL             |      7 |
| SGPT (ALT)                | U/L           | NULL             |      6 |
| Urin - Urobilin           |               |                  |      6 |
| n.batang                  | %             | %                |      6 |
| Basofil                   | %             | %                |      6 |
| SGOT                      | U/L           | U/L              |      6 |
| Urin - Nitrit             |               |                  |      6 |
| Kreatinin                 | mg/dL         | NULL             |      6 |
| SGPT                      | U/L           | U/L              |      5 |
| Hemoglobin - BPJS         | g/dL          | NULL             |      5 |
| Feses - Telur Cacing      |               |                  |      5 |
| Feses - Telur Cacing      |               | NULL             |      5 |
| Feses - Warna             |               | NULL             |      5 |
| SGOT (AST)                | U/L           | NULL             |      5 |
| Gula Darah Sewaktu - BPJS | mg/dL         | NULL             |      4 |
| Feses - Warna             |               |                  |      4 |
| n.segmen                  | %             | NULL             |      4 |
| Feses - Konsistensi       |               |                  |      3 |
| Fases-Leukosit            |               | NULL             |      2 |
| IgM Leptosipra            |               |                  |      2 |
| Gula Darah 2 JPP - BPJS   | mg/dL         | mg/dL            |      2 |
| NS1                       |               | NULL             |      2 |
| Urin - Urobilin           |               | NULL             |      2 |
| Feses - Konsistensi       |               | NULL             |      2 |
| Swab Antigen COVID-19     |               | NULL             |      1 |
| Fases-Sisa Makanan        |               | NULL             |      1 |
| SGPT                      | U/L           | NULL             |      1 |
| Fases-Kista               |               | NULL             |      1 |
| Creatinin                 | mg/dl         | NULL             |      1 |
| HBeag                     |               | NULL             |      1 |
| Anti HCV                  |               | NULL             |      1 |
| Urin - Berat Jenis        |               | NULL             |      1 |
| Urin - Billirubin         |               | NULL             |      1 |
| SGOT                      | U/L           | NULL             |      1 |
| IgM Leptosipra            |               | NULL             |      1 |
| Gula Darah Puasa - BPJS   | mg/dL         | NULL             |      1 |

162 rows in set (0.391 sec)
