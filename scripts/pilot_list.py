"""The list of medicines that have a static Finnish page (scripts/pilot_pages.py), the one source of those pages, of the A to Ö index page
(site/laakkeet.html) and of the medicine addresses in site/sitemap.xml (scripts/sitemap.py). A fixed list: the build never adds to it.
The name "pilot" is from the first five entries; the list is meant to grow.

The list only grows. `data/published_pages.txt` names every address that was published; check_list fails the build, and a test fails, when
the list no longer has one of them. The merge of an entry publishes its page, so an entry and its address in that file are added together
(a test fails when an entry has no line there). Another test compares the list and that file with the base branch of the pull request
(tests/test_medicine_list.py), so removing an address from either fails even when the file is edited with it.
To remove the feature, delete this file, pilot_pages.py, sitemap.py, tests/test_pilot_*.py, tests/test_medicine_list.py, the pilot lines in
pages.py and build.py and `site/laake/` and `site/laakkeet.html` in .gitignore; an address that was published should stay, so remove an entry only
with a decision about its URL.

`slug` is written here, not made from data, so an address never changes when the data changes. The rule it follows (a test checks it):
the trade name, NFKD with the accents dropped, lower case, every other run of characters than a-z and 0-9 as one "-", no "-" at the ends.
Two entries cannot share an address, because the same test checks that the slugs of this list are all different.
`name` and `atc` must both match the register for a notice to belong to the medicine. `substance` is the register's wording, used when
no notice is listed. `vnrs` are the packages listed when the pilot was made: if one of them is listed but does not match `name` and `atc`,
the page is withheld instead of saying that the medicine is not on the list.
"""

import re
import unicodedata
from pathlib import Path

FOLDER = 'laake'
INDEX_FILE = 'laakkeet.html'
PUBLISHED = Path(__file__).resolve().parents[1] / 'data/published_pages.txt'

PILOT = (
    {'slug': 'estradot', 'name': 'Estradot', 'atc': 'G03CA03', 'substance': 'Estradiol hemihydrate', 'vnrs': ('072094', '374310', '507029', '522103')},
    {'slug': 'rybelsus', 'name': 'Rybelsus', 'atc': 'A10BJ06', 'substance': 'Semaglutide', 'vnrs': ('383205',)},
    {'slug': 'elvanse', 'name': 'Elvanse', 'atc': 'N06BA12', 'substance': 'Lisdexamfetamine dimesylate', 'vnrs': ('370333',)},
    {'slug': 'yasmin', 'name': 'Yasmin', 'atc': 'G03AA12', 'substance': 'Drospirenone, Ethinylestradiol', 'vnrs': ('022508', '022519')},
    {'slug': 'nasonex', 'name': 'Nasonex', 'atc': 'R01AD09', 'substance': 'Mometasone furoate monohydrate', 'vnrs': ('474643',)},
    {'slug': 'fycompa', 'name': 'Fycompa', 'atc': 'N03AX22', 'substance': 'Perampanel', 'vnrs': ('090572', '151956', '529403', '576205')},
    {'slug': 'briviact', 'name': 'Briviact', 'atc': 'N03AX23', 'substance': 'Brivaracetam', 'vnrs': ('105616', '160969', '399549', '441730', '522856', '562743')},
    {'slug': 'adempas', 'name': 'Adempas', 'atc': 'C02KX05', 'substance': 'Riociguat', 'vnrs': ('378994', '408469', '519859', '578437')},
    {'slug': 'lixiana', 'name': 'Lixiana', 'atc': 'B01AF03', 'substance': 'Edoxaban tosilate', 'vnrs': ('056500', '078145', '080621', '408102', '579911')},
    {'slug': 'reagila', 'name': 'Reagila', 'atc': 'N05AX15', 'substance': 'Cariprazine hydrochloride', 'vnrs': ('460883', '466313', '528571', '591031')},
    {'slug': 'zonegran', 'name': 'Zonegran', 'atc': 'N03AX15', 'substance': 'Zonisamide', 'vnrs': ('037709', '059566')},
    {'slug': 'arcoxia', 'name': 'Arcoxia', 'atc': 'M01AH05', 'substance': 'Etoricoxib', 'vnrs': ('011207', '011271', '114440')},
    {'slug': 'minirin', 'name': 'Minirin', 'atc': 'H01BA02', 'substance': 'Desmopressin acetate', 'vnrs': ('022246', '022288', '456491')},
    {'slug': 'omnic-ocas', 'name': 'Omnic Ocas', 'atc': 'G04CA02', 'substance': 'Tamsulosin hydrochloride', 'vnrs': ('073430', '077113', '505920')},
    {'slug': 'celebra', 'name': 'Celebra', 'atc': 'M01AH01', 'substance': 'Celecoxib', 'vnrs': ('001120', '390971', '391268')},
    {'slug': 'menopur', 'name': 'Menopur', 'atc': 'G03GA02', 'substance': 'Menotropine', 'vnrs': ('072028', '169281')},
    {'slug': 'zaditen', 'name': 'Zaditen', 'atc': 'S01GX08', 'substance': 'Ketotifen fumarate', 'vnrs': ('569109', '599855')},
    {'slug': 'seroquel-prolong', 'name': 'Seroquel Prolong', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('027933', '119385', '119430')},
    {'slug': 'efient', 'name': 'Efient', 'atc': 'B01AC22', 'substance': 'Prasugrel hydrochloride', 'vnrs': ('034468', '034479', '491966')},
    {'slug': 'apolar', 'name': 'Apolar', 'atc': 'D07AB08', 'substance': 'Desonide', 'vnrs': ('100099', '100107', '117333', '117341')},
    {'slug': 'mirena', 'name': 'Mirena', 'atc': 'G02BA03', 'substance': 'Levonorgestrel', 'vnrs': ('068741', '370212')},
    {'slug': 'lyrica', 'name': 'Lyrica', 'atc': 'N02BF02', 'substance': 'Pregabalin', 'vnrs': ('067194',)},
    {'slug': 'imigran', 'name': 'Imigran', 'atc': 'N02CC01', 'substance': 'Sumatriptan', 'vnrs': ('411918',)},
    {'slug': 'zyprexa', 'name': 'Zyprexa', 'atc': 'N05AH03', 'substance': 'Olanzapine', 'vnrs': ('435285',)},
    {'slug': 'losec-mups', 'name': 'Losec MUPS', 'atc': 'A02BC01', 'substance': 'Omeprazole magnesium', 'vnrs': ('395341',)},
    {'slug': 'ciproxin', 'name': 'Ciproxin', 'atc': 'J01MA02', 'substance': 'Ciprofloxacin hydrochloride', 'vnrs': ('195065',)},
    {'slug': 'atarax', 'name': 'Atarax', 'atc': 'N05BB01', 'substance': 'Hydroxyzine hydrochloride', 'vnrs': ('010168',)},
    {'slug': 'neurontin', 'name': 'Neurontin', 'atc': 'N02BF01', 'substance': 'Gabapentin', 'vnrs': ('495580',)},
    {'slug': 'topimax', 'name': 'Topimax', 'atc': 'N03AX11', 'substance': 'Topiramate', 'vnrs': ('018486',)},
    {'slug': 'imovane', 'name': 'Imovane', 'atc': 'N05CF01', 'substance': 'Zopiclone', 'vnrs': ('512404',)},
    {'slug': 'biquetan', 'name': 'Biquetan', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('037398', '112930', '154547', '404709', '506056', '519544')},
    {'slug': 'ketipinor', 'name': 'Ketipinor', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('384498', '386574', '418144', '586049')},
    {'slug': 'candecam', 'name': 'Candecam', 'atc': 'C09DB07', 'substance': 'Candesartan cilexetil, Amlodipine besylate', 'vnrs': ('426191', '540472')},
    {'slug': 'palmeux', 'name': 'Palmeux', 'atc': 'N05AX13', 'substance': 'Paliperidone palmitate', 'vnrs': ('120928', '178554', '185517', '187219')},
    {'slug': 'losatrix', 'name': 'Losatrix', 'atc': 'C09CA01', 'substance': 'Losartan potassium', 'vnrs': ('041211',)},
    {'slug': 'hukyndra', 'name': 'Hukyndra', 'atc': 'L04AB04', 'substance': 'Adalimumab', 'vnrs': ('406346', '510195')},
    {'slug': 'ontozry', 'name': 'Ontozry', 'atc': 'N03AX25', 'substance': 'Cenobamate', 'vnrs': ('436419', '512933')},
    {'slug': 'hycamtin', 'name': 'HYCAMTIN', 'atc': 'L01CE01', 'substance': 'Topotecan hydrochloride', 'vnrs': ('372204', '537718')},
    {'slug': 'candemox', 'name': 'Candemox', 'atc': 'C09CA06', 'substance': 'Candesartan cilexetil', 'vnrs': ('435278', '483557', '568991', '599317')},
    {'slug': 'opsumit', 'name': 'Opsumit', 'atc': 'C02KX04', 'substance': 'Macitentan', 'vnrs': ('192904', '513548')},
    {'slug': 'myrelez', 'name': 'Myrelez', 'atc': 'H01CB03', 'substance': 'Lanreotide acetate', 'vnrs': ('392697', '449026', '549549')},
    {'slug': 'diacomit', 'name': 'Diacomit', 'atc': 'N03AX17', 'substance': 'Stiripentol', 'vnrs': ('452133',)},
    {'slug': 'botox', 'name': 'Botox', 'atc': 'M03AX01', 'substance': 'Clostridium botulinum type A neurotoxin complex (900 kD)', 'vnrs': ('457936',)},
    {'slug': 'elocon', 'name': 'Elocon', 'atc': 'D07AC13', 'substance': 'Mometasone furoate', 'vnrs': ('116160',)},
    {'slug': 'reminyl', 'name': 'Reminyl', 'atc': 'N06DA04', 'substance': 'Galantamine hydrobromide', 'vnrs': ('017762',)},
    {'slug': 'zyban', 'name': 'Zyban', 'atc': 'N06AX12', 'substance': 'Bupropion hydrochloride', 'vnrs': ('089880',)},
    {'slug': 'atrovent-eco', 'name': 'Atrovent Eco', 'atc': 'R03BB01', 'substance': 'Ipratropium bromide', 'vnrs': ('574917',)},
    {'slug': 'aranesp', 'name': 'Aranesp', 'atc': 'B03XA02', 'substance': 'Darbepoetin alfa', 'vnrs': ('027525',)},
    {'slug': 'estrogel', 'name': 'Estrogel', 'atc': 'G03CA03', 'substance': 'Estradiol hemihydrate', 'vnrs': ('558361',)},
    {'slug': 'lenzetto', 'name': 'Lenzetto', 'atc': 'G03CA03', 'substance': 'Estradiol hemihydrate', 'vnrs': ('053018', '396436')},
    {'slug': 'galantamin-orion', 'name': 'Galantamin Orion', 'atc': 'N06DA04', 'substance': 'Galantamine hydrobromide', 'vnrs': ('050002', '068937', '192182', '372068', '498340')},
    {'slug': 'octreotide-ratiopharm', 'name': 'Octreotide ratiopharm', 'atc': 'H01CB02', 'substance': 'Octreotide acetate', 'vnrs': ('115593', '378425', '511578')},
    {'slug': 'ropinirol-orion', 'name': 'Ropinirol Orion', 'atc': 'N04BC04', 'substance': 'Ropinirole hydrochloride', 'vnrs': ('124989', '373077', '596277')},
    {'slug': 'fluoxetine-vitabalans', 'name': 'Fluoxetine Vitabalans', 'atc': 'N06AB03', 'substance': 'Fluoxetine hydrochloride', 'vnrs': ('138828', '502851')},
    {'slug': 'galantamin-stada', 'name': 'Galantamin Stada', 'atc': 'N06DA04', 'substance': 'Galantamine hydrobromide', 'vnrs': ('059059', '118379', '389404', '469931', '564124')},
    {'slug': 'temozolomide-accord', 'name': 'Temozolomide Accord', 'atc': 'L01AX03', 'substance': 'Temozolomide', 'vnrs': ('093515', '417296', '433028', '480705', '538472', '594530')},
    {'slug': 'quetiapin-hexal', 'name': 'Quetiapin Hexal', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('147881', '404325', '502704')},
    {'slug': 'pamorelin', 'name': 'Pamorelin', 'atc': 'L02AE04', 'substance': 'Triptorelin embonate', 'vnrs': ('425326', '481152')},
    {'slug': 'azithromycin-krka', 'name': 'Azithromycin Krka', 'atc': 'J01FA10', 'substance': 'Azithromycin dihydrate', 'vnrs': ('447026', '447176', '518045')},
    {'slug': 'oxycodone-naloxone-krka', 'name': 'Oxycodone/Naloxone Krka', 'atc': 'N02AA55', 'substance': 'Oxycodone hydrochloride, Naloxone hydrochloride dihydrate', 'vnrs': ('044947', '426738', '490883', '534335')},
    {'slug': 'fingolimod-accord', 'name': 'Fingolimod Accord', 'atc': 'L04AE01', 'substance': 'Fingolimod hydrochloride', 'vnrs': ('063163',)},
    {'slug': 'yaz', 'name': 'Yaz', 'atc': 'G03AA12', 'substance': 'Ethinylestradiol betadex-clathrate, Drospirenone', 'vnrs': ('475804',)},
    {'slug': 'quetiapine-accord', 'name': 'Quetiapine Accord', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('374415', '481017')},
    {'slug': 'doxitin', 'name': 'Doxitin', 'atc': 'J01AA02', 'substance': 'Doxycycline hyclate', 'vnrs': ('180182', '180190', '181230', '454900', '532259')},
    {'slug': 'enalapril-krka', 'name': 'Enalapril Krka', 'atc': 'C09AA02', 'substance': 'Enalapril maleate', 'vnrs': ('023641', '023649', '023710', '023716', '023738')},
    {'slug': 'bisoprolol-ratiopharm', 'name': 'Bisoprolol Ratiopharm', 'atc': 'C07AB07', 'substance': 'Bisoprolol fumarate', 'vnrs': ('005233', '040148', '040160', '079734', '079745', '559147')},
    {'slug': 'bupropion-sandoz', 'name': 'Bupropion Sandoz', 'atc': 'N06AX12', 'substance': 'Bupropion hydrochloride', 'vnrs': ('061920', '087904', '184594', '391418')},
    {'slug': 'isotretinoin-actavis', 'name': 'Isotretinoin Actavis', 'atc': 'D10BA01', 'substance': 'Isotretinoin', 'vnrs': ('013236', '013258', '018735', '018963')},
    {'slug': 'tadalafil-sandoz', 'name': 'Tadalafil Sandoz', 'atc': 'G04BE08', 'substance': 'Tadalafil', 'vnrs': ('084453', '371028', '462238', '479387', '511983')},
    {'slug': 'risperidon-ratiopharm', 'name': 'Risperidon ratiopharm', 'atc': 'N05AX08', 'substance': 'Risperidone', 'vnrs': ('146998', '147139', '163263', '173642', '423197', '468619', '481006', '590590')},
    {'slug': 'wegovy-flextouch', 'name': 'Wegovy FlexTouch', 'atc': 'A10BJ06', 'substance': 'Semaglutide', 'vnrs': ('083408', '145414', '187528', '444264', '479681')},
    {'slug': 'isotretinoin-orifarm', 'name': 'Isotretinoin Orifarm', 'atc': 'D10BA01', 'substance': 'Isotretinoin', 'vnrs': ('034352', '034361', '034370')},
    {'slug': 'sitagliptin-metformin-stada', 'name': 'Sitagliptin/Metformin STADA', 'atc': 'A10BD07', 'substance': 'Sitagliptin hydrochloride monohydrate, Metformin hydrochloride', 'vnrs': ('049623', '436187', '555499')},
    {'slug': 'tiotropium-stada', 'name': 'Tiotropium STADA', 'atc': 'R03BB04', 'substance': 'Tiotropium bromide monohydrate', 'vnrs': ('171628', '196862', '551292')},
    {'slug': 'simvastatin-ratiopharm', 'name': 'Simvastatin Ratiopharm', 'atc': 'C10AA01', 'substance': 'Simvastatin', 'vnrs': ('010908', '010940', '010955', '010966', '136776', '390183', '489092', '529828')},
    {'slug': 'sildenafil-sandoz', 'name': 'Sildenafil Sandoz', 'atc': 'G04BE03', 'substance': 'Sildenafil citrate', 'vnrs': ('106035', '419722', '437610')},
    {'slug': 'rivaroxaban-sandoz', 'name': 'Rivaroxaban Sandoz', 'atc': 'B01AF01', 'substance': 'Rivaroxaban', 'vnrs': ('042600', '080202', '120633', '445274', '478880', '532837', '553196', '573677')},
    {'slug': 'dabigatran-etexilate-sandoz', 'name': 'Dabigatran etexilate Sandoz', 'atc': 'B01AE07', 'substance': 'Dabigatran etexilate mesilate', 'vnrs': ('169188', '455673', '458942', '474070', '538617', '564495')},
    {'slug': 'repaglinide-krka', 'name': 'Repaglinide Krka', 'atc': 'A10BX02', 'substance': 'Repaglinide', 'vnrs': ('039168', '164800', '431948')},
    {'slug': 'etoricoxib-ratiopharm', 'name': 'Etoricoxib Ratiopharm', 'atc': 'M01AH05', 'substance': 'Etoricoxib', 'vnrs': ('040267', '075676', '162769', '190703', '370355', '442399', '469846', '484953')},
    {'slug': 'atorvastatin-ratiopharm', 'name': 'Atorvastatin ratiopharm', 'atc': 'C10AA05', 'substance': 'Atorvastatin calcium', 'vnrs': ('033699', '193076', '197107', '379348', '475086')},
    {'slug': 'topiramat-ratiopharm', 'name': 'Topiramat ratiopharm', 'atc': 'N03AX11', 'substance': 'Topiramate', 'vnrs': ('036551', '036560', '036569', '036578')},
    {'slug': 'mirtazapin-sandoz', 'name': 'Mirtazapin Sandoz', 'atc': 'N06AX11', 'substance': 'Mirtazapine', 'vnrs': ('125050', '499759', '511819')},
    {'slug': 'insulin-lispro-sanofi', 'name': 'Insulin Lispro Sanofi', 'atc': 'A10AB04', 'substance': 'Insulin lispro', 'vnrs': ('058290', '117084', '168299')},
    {'slug': 'tolterodin-ratiopharm', 'name': 'Tolterodin Ratiopharm', 'atc': 'G04BD07', 'substance': 'Tolterodine tartrate', 'vnrs': ('472553', '524198', '561986')},
    {'slug': 'aripiprazole-ratiopharm', 'name': 'Aripiprazole Ratiopharm', 'atc': 'N05AX12', 'substance': 'Aripiprazole', 'vnrs': ('072328', '105522', '114391', '499315')},
    {'slug': 'temozolomid-ratiopharm', 'name': 'Temozolomid ratiopharm', 'atc': 'L01AX03', 'substance': 'Temozolomide', 'vnrs': ('088792', '148003', '507028')},
    {'slug': 'lenalidomide-ratiopharm', 'name': 'Lenalidomide Ratiopharm', 'atc': 'L04AX04', 'substance': 'Lenalidomide hydrochloride hydrate', 'vnrs': ('082137', '125725', '496461', '518792', '582192')},
    {'slug': 'pomalidomide-teva', 'name': 'Pomalidomide Teva', 'atc': 'L04AX06', 'substance': 'Pomalidomide', 'vnrs': ('162383', '463736', '571088')},
    {'slug': 'ansatipin', 'name': 'Ansatipin', 'atc': 'J04AB04', 'substance': 'Rifabutin', 'vnrs': ('160506', '379230', '394090')},
    {'slug': 'pregabalin-krka', 'name': 'Pregabalin Krka', 'atc': 'N02BF02', 'substance': 'Pregabalin', 'vnrs': ('138302', '147788', '169175', '397353', '449485', '468028')},
    {'slug': 'dasatinib-krka', 'name': 'Dasatinib Krka', 'atc': 'L01EA02', 'substance': 'Dasatinib', 'vnrs': ('091667', '188604', '508656')},
    {'slug': 'aprepitant-stada', 'name': 'Aprepitant STADA', 'atc': 'A04AD12', 'substance': 'Aprepitant', 'vnrs': ('034156', '131443', '504517', '528144')},
    {'slug': 'gabapentin-sandoz', 'name': 'Gabapentin Sandoz', 'atc': 'N02BF01', 'substance': 'Gabapentin', 'vnrs': ('130895', '452850', '522499')},
    {'slug': 'usymro', 'name': 'Usymro', 'atc': 'L04AC05', 'substance': 'Ustekinumab', 'vnrs': ('380035', '574479', '581362')},
    {'slug': 'celecoxib-viatris', 'name': 'Celecoxib Viatris', 'atc': 'M01AH01', 'substance': 'Celecoxib', 'vnrs': ('466814', '471030', '477070')},
    {'slug': 'duloxetin-stada', 'name': 'Duloxetin Stada', 'atc': 'N06AX21', 'substance': 'Duloxetine hydrochloride', 'vnrs': ('168806', '189534', '503134', '507610')},
    {'slug': 'duloxetine-accord', 'name': 'Duloxetine Accord', 'atc': 'N06AX21', 'substance': 'Duloxetine hydrochloride', 'vnrs': ('118477', '128047', '567561')},
    {'slug': 'bunalict', 'name': 'Bunalict', 'atc': 'N07BC51', 'substance': 'Buprenorphine hydrochloride, Naloxone hydrochloride dihydrate', 'vnrs': ('174073', '513519')},
    {'slug': 'bupropion-accord', 'name': 'Bupropion Accord', 'atc': 'N06AX12', 'substance': 'Bupropion hydrochloride', 'vnrs': ('446767', '460625')},
    {'slug': 'olanzapin-orion', 'name': 'Olanzapin Orion', 'atc': 'N05AH03', 'substance': 'Olanzapine', 'vnrs': ('067271', '079653', '116091', '182290', '412892', '447665', '469470', '515895', '555027', '559735')},
    {'slug': 'buprenorphine-ratiopharm', 'name': 'Buprenorphine ratiopharm', 'atc': 'N02AE01', 'substance': 'Buprenorphine', 'vnrs': ('116907', '145613', '400508', '478508', '499175', '594343')},
    {'slug': 'gabapentin-accord', 'name': 'Gabapentin Accord', 'atc': 'N02BF01', 'substance': 'Gabapentin', 'vnrs': ('103886', '410715', '445888', '462998')},
    {'slug': 'gabapentin-actavis', 'name': 'Gabapentin Actavis', 'atc': 'N02BF01', 'substance': 'Gabapentin', 'vnrs': ('023303', '023367', '023380', '160144')},
    {'slug': 'olmesartan-medoxomil-krka', 'name': 'Olmesartan medoxomil Krka', 'atc': 'C09CA08', 'substance': 'Olmesartan medoxomil', 'vnrs': ('060992', '443046', '460017', '527159')},
    {'slug': 'quetiapin-ratiopharm', 'name': 'Quetiapin Ratiopharm', 'atc': 'N05AH04', 'substance': 'Quetiapine fumarate', 'vnrs': ('077881', '137635', '477295', '517693')},
    {'slug': 'sumatriptan-sandoz', 'name': 'Sumatriptan Sandoz', 'atc': 'N02CC01', 'substance': 'Sumatriptan succinate', 'vnrs': ('091120', '426401', '537304', '581826')},
    {'slug': 'buprenorphine-stada', 'name': 'Buprenorphine Stada', 'atc': 'N02AE01', 'substance': 'Buprenorphine', 'vnrs': ('415333', '488616', '558456')},
    {'slug': 'fluvastatin-viatris', 'name': 'Fluvastatin Viatris', 'atc': 'C10AA04', 'substance': 'Fluvastatin sodium', 'vnrs': ('405382', '430171', '491272')},
    {'slug': 'nifedipin-alternova', 'name': 'Nifedipin Alternova', 'atc': 'C08CA05', 'substance': 'Nifedipine', 'vnrs': ('101047', '101070', '512829')},
    {'slug': 'olanzapine-accord', 'name': 'Olanzapine Accord', 'atc': 'N05AH03', 'substance': 'Olanzapine', 'vnrs': ('042631', '524126', '564819')},
    {'slug': 'pregabalin-ratiopharm', 'name': 'Pregabalin ratiopharm', 'atc': 'N02BF02', 'substance': 'Pregabalin', 'vnrs': ('078694', '496222', '533955')},
    {'slug': 'sunitinib-ratiopharm', 'name': 'Sunitinib Ratiopharm', 'atc': 'L01EX01', 'substance': 'Sunitinib', 'vnrs': ('131575', '163780', '572402')},
    {'slug': 'alendronat-viatris', 'name': 'Alendronat Viatris', 'atc': 'M05BA04', 'substance': 'Sodium alendronate trihydrate', 'vnrs': ('098217', '384561')},
    {'slug': 'amlodipin-valsartan-orion', 'name': 'Amlodipin/Valsartan Orion', 'atc': 'C09DB01', 'substance': 'Amlodipine besylate, Valsartan', 'vnrs': ('106744', '455513')},
    {'slug': 'apogo-pen', 'name': 'Apogo Pen', 'atc': 'N04BC07', 'substance': 'Apomorphine hydrochloride', 'vnrs': ('140646', '534964')},
    {'slug': 'carvedilol-orion', 'name': 'Carvedilol Orion', 'atc': 'C07AG02', 'substance': 'Carvedilol', 'vnrs': ('402570', '540587')},
    {'slug': 'isotretinoin-orion', 'name': 'Isotretinoin Orion', 'atc': 'D10BA01', 'substance': 'Isotretinoin', 'vnrs': ('025810', '052745')},
    {'slug': 'kaliumklorid-sandoz', 'name': 'Kaliumklorid Sandoz', 'atc': 'A12BA01', 'substance': 'Potassium chloride', 'vnrs': ('386712', '483055')},
    {'slug': 'lorazepam-orion', 'name': 'Lorazepam Orion', 'atc': 'N05BA06', 'substance': 'Lorazepam', 'vnrs': ('477647', '573059')},
    {'slug': 'risperidon-orion', 'name': 'Risperidon Orion', 'atc': 'N05AX08', 'substance': 'Risperidone', 'vnrs': ('143527', '154431')},
    {'slug': 'telmisartan-stada', 'name': 'Telmisartan Stada', 'atc': 'C09CA07', 'substance': 'Telmisartan', 'vnrs': ('068332', '410206')},
    {'slug': 'tolterodine-sandoz', 'name': 'Tolterodine Sandoz', 'atc': 'G04BD07', 'substance': 'Tolterodine tartrate', 'vnrs': ('045283', '091739')},
    {'slug': 'valcyte', 'name': 'Valcyte', 'atc': 'J05AB14', 'substance': 'Valganciclovir hydrochloride', 'vnrs': ('102104', '422679')},
    {'slug': 'zolmitriptan-sandoz', 'name': 'Zolmitriptan Sandoz', 'atc': 'N02CC03', 'substance': 'Zolmitriptan', 'vnrs': ('181303', '546198')},
    {'slug': 'bosentan-accord', 'name': 'Bosentan Accord', 'atc': 'C02KX01', 'substance': 'Bosentan monohydrate', 'vnrs': ('497765',)},
    {'slug': 'desloratadin-orion', 'name': 'Desloratadin Orion', 'atc': 'R06AX27', 'substance': 'Desloratadine', 'vnrs': ('132871',)},
    {'slug': 'temozolomide-teva', 'name': 'Temozolomide Teva', 'atc': 'L01AX03', 'substance': 'Temozolomide', 'vnrs': ('050731',)},
    {'slug': 'felodipin-ratiopharm', 'name': 'Felodipin Ratiopharm', 'atc': 'C08CA02', 'substance': 'Felodipine', 'vnrs': ('010550', '010936', '010980', '044573', '486624', '557982')},
    {'slug': 'rectogesic', 'name': 'Rectogesic', 'atc': 'C05AE01', 'substance': 'Glycerol trinitrate', 'vnrs': ('440051', '444106', '466897')},
    {'slug': 'amlodipin-valsartan-hydrochlorothiazide-orion', 'name': 'Amlodipin/Valsartan/Hydrochlorothiazide Orion', 'atc': 'C09DX01', 'substance': 'Amlodipine besylate, Valsartan, Hydrochlorothiazide', 'vnrs': ('114695', '179486')},
    {'slug': 'buranagel', 'name': 'Buranagel', 'atc': 'M02AA13', 'substance': 'Ibuprofen', 'vnrs': ('036934', '036945')},
    {'slug': 'clopidogrel-viatris', 'name': 'Clopidogrel Viatris', 'atc': 'B01AC04', 'substance': 'Clopidogrel besilate', 'vnrs': ('093547', '153309')},
    {'slug': 'dabigatran-etexilate-stada-nordic', 'name': 'Dabigatran etexilate STADA Nordic', 'atc': 'B01AE07', 'substance': 'Dabigatran etexilate mesilate', 'vnrs': ('189853', '457173')},
    {'slug': 'dasatinib-stada', 'name': 'Dasatinib Stada', 'atc': 'L01EA02', 'substance': 'Dasatinib', 'vnrs': ('027065', '115753')},
    {'slug': 'desmopressin-stada', 'name': 'Desmopressin STADA', 'atc': 'H01BA02', 'substance': 'Desmopressin acetate', 'vnrs': ('138595', '448525')},
    {'slug': 'dimethyl-fumarate-stada', 'name': 'Dimethyl fumarate STADA', 'atc': 'L04AX07', 'substance': 'Dimethyl fumarate', 'vnrs': ('077493', '491796')},
    {'slug': 'eligard', 'name': 'Eligard', 'atc': 'L02AE02', 'substance': 'Leuprorelin acetate', 'vnrs': ('144870', '480949')},
    {'slug': 'enalapril-orion', 'name': 'Enalapril Orion', 'atc': 'C09AA02', 'substance': 'Enalapril maleate', 'vnrs': ('498529', '561010')},
    {'slug': 'enalapril-vitabalans', 'name': 'Enalapril Vitabalans', 'atc': 'C09AA02', 'substance': 'Enalapril maleate', 'vnrs': ('088324', '088333')},
    {'slug': 'ezetimibe-ratiopharm', 'name': 'Ezetimibe ratiopharm', 'atc': 'C10AX09', 'substance': 'Ezetimibe', 'vnrs': ('061749', '539990')},
    {'slug': 'fexofenadine-ratiopharm', 'name': 'Fexofenadine ratiopharm', 'atc': 'R06AX26', 'substance': 'Fexofenadine hydrochloride', 'vnrs': ('484158', '532090')},
    {'slug': 'fixopost', 'name': 'Fixopost', 'atc': 'S01ED51', 'substance': 'Latanoprost, Timolol maleate', 'vnrs': ('455299', '599946')},
    {'slug': 'fusidic-acid-orifarm', 'name': 'Fusidic Acid Orifarm', 'atc': 'D06AX01', 'substance': 'Fusidic acid hemihydrate', 'vnrs': ('102880', '145978')},
    {'slug': 'gefina', 'name': 'Gefina', 'atc': 'G04CB01', 'substance': 'Finasteride', 'vnrs': ('000599', '000616')},
    {'slug': 'konact', 'name': 'Konact', 'atc': 'D01AC08', 'substance': 'Ketoconazole', 'vnrs': ('035087', '035096')},
    {'slug': 'levetiracetam-accord', 'name': 'Levetiracetam Accord', 'atc': 'N03AX14', 'substance': 'Levetiracetam', 'vnrs': ('102182', '502080')},
    {'slug': 'palladon', 'name': 'Palladon', 'atc': 'N02AA03', 'substance': 'Hydromorphone hydrochloride', 'vnrs': ('157227', '462564')},
    {'slug': 'ropinostad', 'name': 'Ropinostad', 'atc': 'N04BC04', 'substance': 'Ropinirole hydrochloride', 'vnrs': ('499473', '542413')},
    {'slug': 'sertralin-ratiopharm', 'name': 'Sertralin ratiopharm', 'atc': 'N06AB06', 'substance': 'Sertraline hydrochloride', 'vnrs': ('081845', '502144')},
    {'slug': 'olanzapine-viatris', 'name': 'Olanzapine Viatris', 'atc': 'N05AH03', 'substance': 'Olanzapine', 'vnrs': ('405982', '541749')},
    {'slug': 'tramadol-retard-sandoz', 'name': 'Tramadol Retard Sandoz', 'atc': 'N02AX02', 'substance': 'Tramadol hydrochloride', 'vnrs': ('370655', '448432')},
    {'slug': 'travoprost-stada', 'name': 'Travoprost Stada', 'atc': 'S01EE04', 'substance': 'Travoprost', 'vnrs': ('084880', '180186')},
    {'slug': 'vildagliptin-metformin-ratiopharm', 'name': 'Vildagliptin/Metformin ratiopharm', 'atc': 'A10BD08', 'substance': 'Vildagliptin, Metformin hydrochloride', 'vnrs': ('153180', '498565')},
    {'slug': 'bisoproact', 'name': 'Bisoproact', 'atc': 'C07AB07', 'substance': 'Bisoprolol fumarate', 'vnrs': ('437165',)},
    {'slug': 'dicloabak', 'name': 'Dicloabak', 'atc': 'S01BC03', 'substance': 'Diclofenac sodium', 'vnrs': ('579309',)},
    {'slug': 'diuramin', 'name': 'Diuramin', 'atc': 'C03EA01', 'substance': 'Amiloride hydrochloride dihydrate, Hydrochlorothiazide', 'vnrs': ('032706',)},
    {'slug': 'dutasteride-medical-valley', 'name': 'Dutasteride Medical Valley', 'atc': 'G04CB02', 'substance': 'Dutasteride', 'vnrs': ('161925',)},
    {'slug': 'fulvestrant-ratiopharm', 'name': 'Fulvestrant ratiopharm', 'atc': 'L02BA03', 'substance': 'Fulvestrant', 'vnrs': ('568748',)},
    {'slug': 'herpolips', 'name': 'Herpolips', 'atc': 'D06BB03', 'substance': 'Aciclovir', 'vnrs': ('550863',)},
    {'slug': 'hydroxyzine-orifarm', 'name': 'Hydroxyzine Orifarm', 'atc': 'N05BB01', 'substance': 'Hydroxyzine hydrochloride', 'vnrs': ('403190',)},
    {'slug': 'icatibant-ratiopharm', 'name': 'Icatibant ratiopharm', 'atc': 'B06AC02', 'substance': 'Icatibant acetate', 'vnrs': ('403095',)},
    {'slug': 'losarstad-comp', 'name': 'Losarstad Comp', 'atc': 'C09DA01', 'substance': 'Losartan potassium, Hydrochlorothiazide', 'vnrs': ('084164',)},
    {'slug': 'marzine', 'name': 'Marzine', 'atc': 'R06AE03', 'substance': 'Cyclizine hydrochloride', 'vnrs': ('381524',)},
    {'slug': 'moxifloxacin-orion', 'name': 'Moxifloxacin Orion', 'atc': 'J01MA14', 'substance': 'Moxifloxacin hydrochloride', 'vnrs': ('499390',)},
    {'slug': 'oftastad-comp', 'name': 'Oftastad comp', 'atc': 'S01ED51', 'substance': 'Latanoprost, Timolol maleate', 'vnrs': ('149437',)},
    {'slug': 'oxycodone-naloxone-stada', 'name': 'Oxycodone/Naloxone Stada', 'atc': 'N02AA55', 'substance': 'Oxycodone hydrochloride, Naloxone hydrochloride dihydrate', 'vnrs': ('495426',)},
    {'slug': 'pedippi', 'name': 'Pedippi', 'atc': 'A02BC01', 'substance': 'Omeprazole', 'vnrs': ('038998',)},
    {'slug': 'pioglitazone-accord', 'name': 'Pioglitazone Accord', 'atc': 'A10BG03', 'substance': 'Pioglitazone hydrochloride', 'vnrs': ('172376',)},
    {'slug': 'remsima', 'name': 'Remsima', 'atc': 'L04AB02', 'substance': 'Infliximab', 'vnrs': ('399003',)},
    {'slug': 'rivastigmin-orion', 'name': 'Rivastigmin Orion', 'atc': 'N06DA03', 'substance': 'Rivastigmine hydrogen tartrate', 'vnrs': ('047612',)},
    {'slug': 'sitagliptin-grindeks', 'name': 'Sitagliptin Grindeks', 'atc': 'A10BH01', 'substance': 'Sitagliptin hydrochloride monohydrate', 'vnrs': ('435250',)},
    {'slug': 'sitagliptin-metformin-sandoz', 'name': 'Sitagliptin/Metformin Sandoz', 'atc': 'A10BD07', 'substance': 'Metformin hydrochloride, Sitagliptin hydrochloride monohydrate', 'vnrs': ('545296',)},
    {'slug': 'sunitinib-accord', 'name': 'Sunitinib Accord', 'atc': 'L01EX01', 'substance': 'Sunitinib', 'vnrs': ('067216',)},
    {'slug': 'valproat-sandoz', 'name': 'Valproat Sandoz', 'atc': 'N03AG01', 'substance': 'Sodium valproate, Valproic acid', 'vnrs': ('417276',)},
    {'slug': 'valsartore-comp', 'name': 'Valsartore Comp', 'atc': 'C09DA03', 'substance': 'Valsartan, Hydrochlorothiazide', 'vnrs': ('394850',)},
    {'slug': 'yargesa', 'name': 'Yargesa', 'atc': 'A16AX06', 'substance': 'Miglustat', 'vnrs': ('470327',)},
    {'slug': 'yellox', 'name': 'Yellox', 'atc': 'S01BC11', 'substance': 'Bromfenac sodium sesquihydrate', 'vnrs': ('464956',)},
    {'slug': 'zopitin', 'name': 'Zopitin', 'atc': 'N05CF01', 'substance': 'Zopiclone', 'vnrs': ('028988',)},
    {'slug': 'zumenon', 'name': 'Zumenon', 'atc': 'G03CA03', 'substance': 'Estradiol hemihydrate', 'vnrs': ('524470',)},
    {'slug': 'diprosalic', 'name': 'Diprosalic', 'atc': 'D07XC01', 'substance': 'Betamethasone dipropionate, Salicylic acid', 'vnrs': ('082040', '418673')},
    {'slug': 'slenyto', 'name': 'Slenyto', 'atc': 'N05CH01', 'substance': 'Melatonin', 'vnrs': ('119413', '491327')},
    {'slug': 'rameam', 'name': 'Rameam', 'atc': 'C09BB07', 'substance': 'Ramipril, Amlodipine besylate', 'vnrs': ('072013', '522491', '555032')},
    {'slug': 'cotrim-forte', 'name': 'Cotrim Forte', 'atc': 'J01EE01', 'substance': 'Trimethoprim, Sulfamethoxazole', 'vnrs': ('101744', '404541')},
    {'slug': 'esomeprazol-orion', 'name': 'Esomeprazol Orion', 'atc': 'A02BC05', 'substance': 'Esomeprazole magnesium', 'vnrs': ('402083', '591465')},
    {'slug': 'tizanidin-orion', 'name': 'Tizanidin Orion', 'atc': 'M03BX02', 'substance': 'Tizanidine', 'vnrs': ('062137', '062159')},
    {'slug': 'desmopressin-sandoz', 'name': 'Desmopressin Sandoz', 'atc': 'H01BA02', 'substance': 'Desmopressin acetate', 'vnrs': ('416337',)},
    {'slug': 'fampyra', 'name': 'Fampyra', 'atc': 'N07XX07', 'substance': 'Fampridine', 'vnrs': ('380901',)},
    {'slug': 'ikervis', 'name': 'Ikervis', 'atc': 'S01XA18', 'substance': 'Ciclosporin', 'vnrs': ('121171',)},
    {'slug': 'lenalidomide-stada', 'name': 'Lenalidomide Stada', 'atc': 'L04AX04', 'substance': 'Lenalidomide', 'vnrs': ('095949',)},
    {'slug': 'pratsiol', 'name': 'Pratsiol', 'atc': 'C02CA01', 'substance': 'Prazosin hydrochloride', 'vnrs': ('013557', '013722')},
    {'slug': 'desogestrel-ratiopharm', 'name': 'Desogestrel Ratiopharm', 'atc': 'G03AC09', 'substance': 'Desogestrel', 'vnrs': ('081708',)},
    {'slug': 'etoricoxib-krka', 'name': 'Etoricoxib Krka', 'atc': 'M01AH05', 'substance': 'Etoricoxib', 'vnrs': ('163453', '443922', '593527')},
    {'slug': 'bisoprolol-vitabalans', 'name': 'Bisoprolol Vitabalans', 'atc': 'C07AB07', 'substance': 'Bisoprolol hemifumarate', 'vnrs': ('180820', '581317')},
    {'slug': 'napromex', 'name': 'Napromex', 'atc': 'M01AE02', 'substance': 'Naproxen', 'vnrs': ('139766',)},
    {'slug': 'posaconazole-stada', 'name': 'Posaconazole STADA', 'atc': 'J02AC04', 'substance': 'Posaconazole', 'vnrs': ('535763',)},
    {'slug': 'pramipexol-stada', 'name': 'Pramipexol Stada', 'atc': 'N04BC05', 'substance': 'Pramipexole dihydrochloride monohydrate', 'vnrs': ('589646',)},
    {'slug': 'renitec-comp', 'name': 'Renitec Comp', 'atc': 'C09BA02', 'substance': 'Enalapril maleate, Hydrochlorothiazide', 'vnrs': ('446393',)},
    {'slug': 'rismyl', 'name': 'Rismyl', 'atc': 'N05AX08', 'substance': 'Risperidone', 'vnrs': ('077385',)},
    {'slug': 'serkep', 'name': 'Serkep', 'atc': 'R03AK06', 'substance': 'Salmeterol xinafoate, Fluticasone propionate', 'vnrs': ('432208',)},
)


def path(entry):
    return f"{FOLDER}/{entry['slug']}.html"


def slugify(name):
    plain = ''.join(c for c in unicodedata.normalize('NFKD', name) if not unicodedata.combining(c))
    return re.sub(r'[^a-z0-9]+', '-', plain.lower()).strip('-')


def published():
    """The addresses (`laake/<slug>.html`) that were published, from data/published_pages.txt (one for each line; `#` starts a comment)."""
    lines = (line.split('#')[0].strip() for line in PUBLISHED.read_text(encoding='utf-8').splitlines())
    return [line for line in lines if line]


def check_list(entries, published_addresses=None):
    """The problems of a list of entries, as sentences. Empty when the list is valid.
    - every slug follows the rule above and is unique; the name, the ATC code with the name and the VNRs are not used twice;
    - no name is the start of another name (for example "Seroquel" and "Seroquel Prolong"): a page that says "no notice for Seroquel" next
      to a listed "Seroquel Prolong" can be read as "the family is fine", so such a pair is a decision, not a default;
    - no ATC code starts with Q: a Q code is a veterinary medicine, and the pages are for medicines for people;
    - the list has every address that was published."""
    problems = []
    names = [m['name'].strip().casefold() for m in entries]
    slugs = [m['slug'] for m in entries]
    for m in entries:
        if m['slug'] != slugify(m['name']):
            problems.append(f"the address of {m['name']} is not {slugify(m['name'])}")
    problems += [f'two entries have the address {s}' for s in sorted({s for s in slugs if slugs.count(s) > 1})]
    problems += [f'two entries have the name {n}' for n in sorted({n for n in names if names.count(n) > 1})]
    problems += [f"the ATC code {m['atc']} of {m['name']} starts with Q (a veterinary medicine): the pages are for medicines for people"
                 for m in entries if m['atc'].strip().upper().startswith('Q')]
    for a in sorted(set(names)):
        problems += [f'the name {a} is the start of the name {b}' for b in sorted(set(names)) if a != b and b.startswith(a)]
    vnrs = [v for m in entries for v in m['vnrs']]
    problems += [f'two entries have the VNR {v}' for v in sorted({v for v in vnrs if vnrs.count(v) > 1})]
    kept = {path(m) for m in entries}
    problems += [f'the published address {a} is no longer in the list' for a in (published() if published_addresses is None else published_addresses) if a not in kept]
    return problems
