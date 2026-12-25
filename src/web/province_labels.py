"""Historical place-name options for source text, not a current administrative map."""
import re
import unicodedata

# Keep historical names because the source spans 2022–2026; do not infer mergers.
PROVINCE_LABELS = tuple('''An Giang
Bà Rịa - Vũng Tàu
Bắc Giang
Bắc Kạn
Bạc Liêu
Bắc Ninh
Bến Tre
Bình Định
Bình Dương
Bình Phước
Bình Thuận
Cà Mau
Cần Thơ
Cao Bằng
Đà Nẵng
Đắk Lắk
Đắk Nông
Điện Biên
Đồng Nai
Đồng Tháp
Gia Lai
Hà Giang
Hà Nam
Hà Nội
Hà Tĩnh
Hải Dương
Hải Phòng
Hậu Giang
Hòa Bình
Hồ Chí Minh
Huế
Hưng Yên
Khánh Hòa
Kiên Giang
Kon Tum
Lai Châu
Lâm Đồng
Lạng Sơn
Lào Cai
Long An
Nam Định
Nghệ An
Ninh Bình
Ninh Thuận
Phú Thọ
Phú Yên
Quảng Bình
Quảng Nam
Quảng Ngãi
Quảng Ninh
Quảng Trị
Sóc Trăng
Sơn La
Tây Ninh
Thái Bình
Thái Nguyên
Thanh Hóa
Thừa Thiên Huế
Tiền Giang
Trà Vinh
Tuyên Quang
Vĩnh Long
Vĩnh Phúc
Yên Bái'''.splitlines())


def _key(value):
    return ' '.join(unicodedata.normalize('NFC', str(value)).casefold().replace('-', ' ').split())

_LOOKUP = {_key(label): label for label in PROVINCE_LABELS}
_LOOKUP.update({'hcm':'Hồ Chí Minh', 'hồ chí minh city':'Hồ Chí Minh',
                'tphcm':'Hồ Chí Minh', 'ha noi':'Hà Nội',
                'ho chi minh':'Hồ Chí Minh', 'ho chi minh city':'Hồ Chí Minh'})


def province_label(value):
    """Accept whole province labels only; never promote a street/district to a province."""
    text = _key(value)
    text = re.sub(r'^(?:tỉnh|thành phố|tp\.?\s*)\s*', '', text)
    text = re.sub(r',?\s+(?:việt nam|vietnam)$', '', text).strip(' ,.')
    return _LOOKUP.get(text)


def province_options(rows, limit=100):
    counts = {}
    for value, count in rows:
        label = province_label(value)
        if label:
            counts[label] = counts.get(label, 0) + count
    return sorted(counts, key=lambda label: (-counts[label], label))[:limit]
