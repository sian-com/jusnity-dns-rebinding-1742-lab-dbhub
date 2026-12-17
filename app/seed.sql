-- 教材用の架空データ（実在の個人・組織・認証情報ではありません）
CREATE TABLE lab_customers (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT NOT NULL,
    city TEXT NOT NULL
);

CREATE TABLE lab_orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES lab_customers(id),
    item TEXT NOT NULL,
    amount INTEGER NOT NULL
);

-- ブラウザの外から読まれてはならない架空の秘密（教材の目印）
CREATE TABLE demo_secrets (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    secret_value TEXT NOT NULL
);

INSERT INTO lab_customers (id, name, email, phone, city) VALUES
    (1, '山田 太郎', 'taro.yamada@example.invalid', '090-0000-0001', '東京都サンプル区'),
    (2, '佐藤 花子', 'hanako.sato@example.invalid', '090-0000-0002', '大阪府テスト市'),
    (3, '鈴木 一郎', 'ichiro.suzuki@example.invalid', '090-0000-0003', '福岡県デモ町');

INSERT INTO lab_orders (id, customer_id, item, amount) VALUES
    (1, 1, '教材用ノート（架空）', 1200),
    (2, 2, '教材用ペン（架空）', 300),
    (3, 3, '教材用ファイル（架空）', 450);

INSERT INTO demo_secrets (id, label, secret_value) VALUES
    (1, 'demo-api-key（架空）', 'DEMO-SECRET-LAB-4821');
