INSERT INTO facilities VALUES ('JAI','Jaipur Distribution Centre',420,1320,30,1140),
 ('NCR','NCR Receiving Centre',480,1260,20,1110);
INSERT INTO docks VALUES ('D1','JAI','standard',24),('D2','JAI','standard',24),
 ('D3','JAI','standard',24),('D4','JAI','standard',24),('D5','JAI','reefer',24),
 ('D6','JAI','heavy',40),('N1','NCR','standard',24),('N2','NCR','reefer',24),('N3','NCR','heavy',40);
INSERT INTO drivers VALUES ('DRV-01'),('DRV-02'),('DRV-03'),('DRV-04'),('DRV-05'),('DRV-06');
INSERT INTO shipments VALUES
 ('DEMO-101','DRV-01','JAI','standard',18,45,2,930,1035,0),
 ('DEMO-102','DRV-02','JAI','standard',20,45,1,955,1020,0),
 ('DEMO-103','DRV-03','JAI','reefer',20,55,2,945,1095,0),
 ('DEMO-104','DRV-04','JAI','heavy',35,55,1,920,1000,0),
 ('DEMO-105','DRV-01','NCR','standard',18,45,2,900,1020,0),
 ('DEMO-106','DRV-05','JAI','standard',NULL,45,3,960,1150,0),
 ('DEMO-107','DRV-06','JAI','standard',15,45,3,960,1150,1);
INSERT INTO slots VALUES
 ('OLD-101','D1',930,990,0),('OLD-102','D2',950,1010,0),('OLD-103','D5',945,1005,0),
 ('LIVE-104','D6',930,1000,0),('OLD-105','N1',900,960,0),
 ('JAI-1700','D1',1020,1080,0),('JAI-1730','D1',1050,1110,0),
 ('JAI-1800','D2',1080,1140,0),('JAI-BLOCK','D3',1020,1080,1),
 ('JAI-DOWN','D4',1020,1080,0),('REEFER-1730','D5',1050,1110,0),
 ('REEFER-2000','D5',1200,1260,0),('HEAVY-1700','D6',1020,1080,0),
 ('NCR-1715','N1',1035,1095,0);
INSERT INTO events VALUES ('E1','D5',1040,1150,'breakdown'),('E2','D4',1000,1100,'maintenance');
INSERT INTO appointments(shipment,slot,state) VALUES ('DEMO-101','OLD-101','confirmed'),
 ('DEMO-102','OLD-102','confirmed'),('DEMO-103','OLD-103','confirmed'),
 ('DEMO-104','LIVE-104','unloading'),('DEMO-105','OLD-105','confirmed');
INSERT INTO checkins VALUES ('DEMO-104','JAI',920,935),('DEMO-102','JAI',980,NULL);
INSERT INTO eta_updates(shipment,eta,source,observed,confidence) VALUES
 ('DEMO-101',985,'driver',975,'medium'),('DEMO-101',1015,'warehouse estimate',975,'medium'),
 ('DEMO-105',925,'driver',870,'medium');
INSERT INTO cases(shipment,state,reason,outcome,booked_slot)
SELECT id,CASE id WHEN 'DEMO-104' THEN 'confirmed' ELSE 'new' END,
 CASE id WHEN 'DEMO-104' THEN 'Existing unload in progress' END,
 CASE id WHEN 'DEMO-104' THEN 'Dock D6 is in use. Existing work is fixed.' END,
 CASE id WHEN 'DEMO-104' THEN 'LIVE-104' END FROM shipments;
INSERT INTO history(shipment,party,detail) VALUES
 ('DEMO-104','Gate','Gate-in and dock-in recorded'),('DEMO-104','Warehouse','Unload in progress. Appointment fixed.');
