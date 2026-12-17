ALTER TABLE products
    ADD COLUMN price_on_request INTEGER NOT NULL DEFAULT 0;

ALTER TABLE products
    ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1;

UPDATE products
SET is_active = 0
WHERE name IN (
    'AeroTune Wireless Headphones',
    'PulseFit Smart Watch',
    'Nova Phone 128GB',
    'Everyday Laptop 14',
    'Trailblazer Backpack',
    'HydraSteel Bottle',
    'Luma Desk Lamp',
    'BrewMate Coffee Maker',
    'Focus Mechanical Keyboard',
    'SoundPod Mini Speaker',
    'MoveWell Yoga Mat',
    'SnapShot Digital Camera'
);

INSERT OR IGNORE INTO products
    (name, category, price, description, stock, price_on_request, is_active)
VALUES
    ('CZ DYE NAGASH', 'Gold necklaces', '0',
     'Lalithaa Jewellery reference GNE09951; listed as 91.6% purity with 94.15 g net weight. Price and availability by inquiry.',
     0, 1, 1),
    ('GOLD NAGASH NECKLACE', 'Gold necklaces', '0',
     'A gold necklace listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry.',
     0, 1, 1),
    ('Diamond Necklace and Earring Set', 'Diamond jewellery', '0',
     'A necklace and earring set listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry.',
     0, 1, 1),
    ('Yellow Gold Diamond Necklace Set', 'Diamond jewellery', '0',
     'A yellow-gold diamond necklace set listed in the Lalithaa Jewellery catalogue. Price and availability by inquiry.',
     0, 1, 1),
    ('Gold Ring · GRI0080011', 'Gold rings', '0',
     'Lalithaa Jewellery product reference GRI0080011. Price and availability by inquiry.',
     0, 1, 1),
    ('Gold Ring · GRI0080022', 'Gold rings', '0',
     'Lalithaa Jewellery product reference GRI0080022. Price and availability by inquiry.',
     0, 1, 1),
    ('Gold Ring · GRI0080006', 'Gold rings', '0',
     'Lalithaa Jewellery product reference GRI0080006. Price and availability by inquiry.',
     0, 1, 1),
    ('Gold Ring · GRI0080008', 'Gold rings', '0',
     'Lalithaa Jewellery product reference GRI0080008. Price and availability by inquiry.',
     0, 1, 1);
