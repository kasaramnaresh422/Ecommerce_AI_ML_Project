UPDATE products
SET price = ROUND(price * 92.10, 2)
WHERE (name = 'AeroTune Wireless Headphones' AND price = 79.99)
   OR (name = 'PulseFit Smart Watch' AND price = 129.00)
   OR (name = 'Nova Phone 128GB' AND price = 549.00)
   OR (name = 'Everyday Laptop 14' AND price = 899.00)
   OR (name = 'Trailblazer Backpack' AND price = 64.50)
   OR (name = 'HydraSteel Bottle' AND price = 28.00)
   OR (name = 'Luma Desk Lamp' AND price = 42.00)
   OR (name = 'BrewMate Coffee Maker' AND price = 89.95)
   OR (name = 'Focus Mechanical Keyboard' AND price = 74.00)
   OR (name = 'SoundPod Mini Speaker' AND price = 45.00)
   OR (name = 'MoveWell Yoga Mat' AND price = 35.00)
   OR (name = 'SnapShot Digital Camera' AND price = 329.00);

UPDATE order_items
SET unit_price = ROUND(unit_price * 92.10, 2);

UPDATE orders
SET total = ROUND(total * 92.10, 2);

UPDATE sales_history
SET revenue = ROUND(revenue * 92.10, 2);
