-- =====================================================================
--  Starter data (v2). Run AFTER schema.sql and schema_v2.sql.
--  Branch list compiled from public sources in December 2026. Please check
--  it with your team. Branches marked active = false are reported as opening
--  or planned: switch them on in Admin → Branches when they are trading.
--  GPS pins: leave empty. The first salesman check-in at each branch saves
--  the pin automatically, and the director can correct it later.
-- =====================================================================

insert into public.chains (name, name_ar, color, sort_order) values
  ('Lulu Hypermarket',     'لولو هايبرماركت',   '#16a34a', 1),
  ('Grand Hyper',          'جراند هايبر',        '#dc2626', 2),
  ('City Hypermarket',     'سيتي هايبرماركت',    '#2563eb', 3),
  ('Al Nasser Hypermarket','النصر هايبر ماركت',  '#9333ea', 4),
  ('HyperMax',             'هايبر ماكس',         '#ea580c', 5)
on conflict (name) do update set name_ar = excluded.name_ar, color = excluded.color, sort_order = excluded.sort_order;

-- v1 installs called it "City Hyper": move those branches over and drop the old chain
update public.branches set chain_id = (select id from public.chains where name = 'City Hypermarket')
where chain_id = (select id from public.chains where name = 'City Hyper');
delete from public.chains where name = 'City Hyper';
-- remove v1 placeholder branches ("Lulu Branch 01" …) that were never visited
delete from public.branches b
where b.name ~ ' Branch [0-9]+$'
  and not exists (select 1 from public.visits v where v.branch_id = b.id);

insert into public.branches (chain_id, name, name_ar, area, active)
select c.id, b.name, b.name_ar, b.area, b.active
from (values
  -- ---------------- Lulu Hypermarket (19 reported) ----------------
  ('Lulu Hypermarket', 'Lulu Al Rai',                         'لولو الري',                     'Al Rai',            true),
  ('Lulu Hypermarket', 'Lulu Al Dajeej',                      'لولو الضجيج',                   'Dajeej',            true),
  ('Lulu Hypermarket', 'Lulu Al Salam Mall Salmiya',          'لولو السلام مول - السالمية',    'Salmiya',           true),
  ('Lulu Hypermarket', 'Lulu Fahaheel',                       'لولو الفحيحيل',                 'Fahaheel',          true),
  ('Lulu Hypermarket', 'Lulu Center Fahaheel',                'لولو سنتر الفحيحيل',            'Fahaheel',          true),
  ('Lulu Hypermarket', 'Lulu Al Qurain',                      'لولو القرين',                   'Qurain',            true),
  ('Lulu Hypermarket', 'Lulu Egaila Sama Mall',               'لولو العقيلة - سما مول',        'Egaila',            true),
  ('Lulu Hypermarket', 'Lulu Center Jahra Mall',              'لولو سنتر الجهراء مول',         'Jahra',             true),
  ('Lulu Hypermarket', 'Lulu Jahra Al Wurud',                 'لولو الجهراء - الورود',         'Jahra',             true),
  ('Lulu Hypermarket', 'Lulu Hawally',                        'لولو حولي',                     'Hawally',           true),
  ('Lulu Hypermarket', 'Lulu Daily Fresh Hawally',            'لولو ديلي فريش حولي',           'Hawally',           true),
  ('Lulu Hypermarket', 'Lulu Express Fresh Khaitan',          'لولو إكسبريس خيطان',            'Khaitan',           true),
  ('Lulu Hypermarket', 'Lulu Express Fresh Farwaniya',        'لولو إكسبريس الفروانية',        'Farwaniya',         true),
  ('Lulu Hypermarket', 'Lulu Express Qibla',                  'لولو إكسبريس القبلة',           'Kuwait City',       true),
  ('Lulu Hypermarket', 'Lulu Jaber Al Ahmad Jaber Mall',      'لولو جابر الأحمد - جابر مول',   'Jaber Al Ahmad',    true),
  ('Lulu Hypermarket', 'Lot Store Walkmall Salmiya',          'لوت ستور ووك مول السالمية',     'Salmiya',           false),
  ('Lulu Hypermarket', 'Lulu Fresh Market Sabah Al Salem',    'لولو فريش ماركت صباح السالم',   'Sabah Al Salem',    false),
  ('Lulu Hypermarket', 'Lulu Express Hessah Al Mubarak',      'لولو إكسبريس حصة المبارك',      'Hessah Al Mubarak', false),
  ('Lulu Hypermarket', 'Lulu Al Mutlaa Beyout Plus Mall',     'لولو المطلاع - بيوت بلس مول',   'Al Mutlaa',         false),
  -- ---------------- Grand Hyper (25) ----------------
  ('Grand Hyper', 'Grand Hyper Fahaheel',          'جراند هايبر الفحيحيل',       'Fahaheel',       true),
  ('Grand Hyper', 'Grand Hyper Kuwait City',       'جراند هايبر مدينة الكويت',   'Kuwait City',    true),
  ('Grand Hyper', 'Grand Hyper Hawally Ibn Khaldoun','جراند هايبر حولي - ابن خلدون','Hawally',      true),
  ('Grand Hyper', 'Grand Hyper Hawally Tunis St',  'جراند هايبر حولي - شارع تونس','Hawally',       true),
  ('Grand Hyper', 'Grand Hyper Jleeb',             'جراند هايبر الجليب',         'Jleeb',          true),
  ('Grand Hyper', 'Grand Hyper Jleeb 2',           'جراند هايبر الجليب 2',       'Jleeb',          true),
  ('Grand Hyper', 'Grand Hyper Farwaniya',         'جراند هايبر الفروانية',      'Farwaniya',      true),
  ('Grand Hyper', 'Grand Hyper Mahboula',          'جراند هايبر المهبولة',       'Mahboula',       true),
  ('Grand Hyper', 'Grand Hyper Mahboula 2',        'جراند هايبر المهبولة 2',     'Mahboula',       true),
  ('Grand Hyper', 'Grand Hyper Khaitan',           'جراند هايبر خيطان',          'Khaitan',        true),
  ('Grand Hyper', 'Grand Hyper Al Rai',            'جراند هايبر الري',           'Al Rai',         true),
  ('Grand Hyper', 'Grand Hyper Souk Al Kabeer',    'جراند هايبر السوق الكبير',   'Kuwait City',    true),
  ('Grand Hyper', 'Grand Hyper Mangaf',            'جراند هايبر المنقف',         'Mangaf',         true),
  ('Grand Hyper', 'Grand Hyper Salmiya',           'جراند هايبر السالمية',       'Salmiya',        true),
  ('Grand Hyper', 'Grand Hyper Riggae',            'جراند هايبر الرقعي',         'Riggae',         true),
  ('Grand Hyper', 'Grand Hyper Riggae 2',          'جراند هايبر الرقعي 2',       'Riggae',         true),
  ('Grand Hyper', 'Grand Hyper Jahra',             'جراند هايبر الجهراء',        'Jahra',          true),
  ('Grand Hyper', 'Grand Hyper Sabah Al Salem',    'جراند هايبر صباح السالم',    'Sabah Al Salem', true),
  ('Grand Hyper', 'Grand Hyper Sulaibiya',         'جراند هايبر الصليبية',       'Sulaibiya',      true),
  ('Grand Hyper', 'Grand Hyper Shuwaikh',          'جراند هايبر الشويخ',         'Shuwaikh',       true),
  ('Grand Hyper', 'Grand Hyper Mirqab',            'جراند هايبر المرقاب',        'Mirqab',         true),
  ('Grand Hyper', 'Grand Hyper Egaila',            'جراند هايبر العقيلة',        'Egaila',         true),
  ('Grand Hyper', 'Grand Hyper Shaab',             'جراند هايبر الشعب',          'Shaab',          true),
  ('Grand Hyper', 'Grand Hyper Salwa',             'جراند هايبر سلوى',           'Salwa',          true),
  ('Grand Hyper', 'Grand Hyper Qurain',            'جراند هايبر القرين',         'Qurain',         true),
  -- ---------------- City Hypermarket (known stores; add the rest) ----------------
  ('City Hypermarket', 'City Hyper Shuwaikh',            'سيتي هايبر الشويخ',           'Shuwaikh', true),
  ('City Hypermarket', 'City Hyper Salmiya',             'سيتي هايبر السالمية',         'Salmiya',  true),
  ('City Hypermarket', 'City Hyper Dajeej',              'سيتي هايبر الضجيج',           'Dajeej',   true),
  ('City Hypermarket', 'City Hyper Hawally Muhallab Mall','سيتي هايبر حولي - المهلب مول','Hawally', true),
  ('City Hypermarket', 'City Hyper Ahmadi Habara Plaza', 'سيتي هايبر الأحمدي',          'Ahmadi',   true),
  ('City Hypermarket', 'City Hyper Qurain',              'سيتي هايبر القرين',           'Qurain',   true),
  ('City Hypermarket', 'City Hyper Egaila',              'سيتي هايبر العقيلة',          'Egaila',   true),
  -- ---------------- Al Nasser Hypermarket ----------------
  ('Al Nasser Hypermarket', 'Al Nasser Salmiya First Mall', 'النصر السالمية - فيرست مول', 'Salmiya', true),
  -- ---------------- HyperMax (5 stores, ex-Carrefour; add the rest) ----------------
  ('HyperMax', 'HyperMax The Avenues',      'هايبر ماكس الأفنيوز',      'Al Rai',  true),
  ('HyperMax', 'HyperMax Hawally Salmiya',  'هايبر ماكس حولي السالمية', 'Hawally', true)
) as b(chain, name, name_ar, area, active)
join public.chains c on c.name = b.chain
on conflict (chain_id, name) do nothing;

-- Products: our SKUs, sold in packs of 20 bottles
update public.products set name = '200 ml × 20', name_ar = '٢٠٠ مل × ٢٠', pack_size = 20 where size_ml = 200;
update public.products set name = '330 ml × 20', name_ar = '٣٣٠ مل × ٢٠', pack_size = 20 where size_ml = 330;
insert into public.products (name, name_ar, size_ml, pack_size, sort_order)
select * from (values
  ('200 ml × 20', '٢٠٠ مل × ٢٠', 200, 20, 1),
  ('330 ml × 20', '٣٣٠ مل × ٢٠', 330, 20, 2)
) v(name, name_ar, size_ml, pack_size, sort_order)
where not exists (select 1 from public.products);

-- ---------------------------------------------------------------------
-- Make yourself the director (replace the email, run after you sign up):
-- update public.profiles set role = 'director', full_name = 'Sales Director'
-- where id = (select id from auth.users where email = 'director@yourcompany.com');
--
-- Finance director (read-only): create the login in Admin → Team with role "Finance (view only)"
-- ---------------------------------------------------------------------
