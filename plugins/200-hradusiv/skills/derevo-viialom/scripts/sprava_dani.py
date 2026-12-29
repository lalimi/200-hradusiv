"""Спільне для zi_spravy.py і gedcom_spravy.py: читає реєстри справи (формат скіла hlybokyi-poshuk), імена, стать, зв'язки."""
import collections, csv, json, os, re
from datetime import date

DOVEDENO = {'single-source', 'corroborated', 'strongly-corroborated'}
# розповідь, чуже дерево, рядок індексу чи упорядкована збірка: ще не документ
NE_DOK = re.compile(r'(?i)testimon|interview|oral|recollect|memor|family[- ]account|user-tree|розпов|зі слів|спогад|чуже дерево|\bindex|compilation|покажчик')
NAZVANO = re.compile(r'(?i)(?<!не )(?<!not )(прямо наз|названо|називає|directly name|names (the|both|his|her))')
NE_NAZVANO = re.compile(r"(?i)(?<!\w)не\s+(?:прямо\s+)?(?:назв|назив)|not (?:directly )?nam|does not (?:directly )?name"
                        r"|(?=.*(?:батьк(?!ов)|батечк|тат[аоу]|мат[іие]|мам|чолові|дружин|подруж|шлюб|імен|ім['’ʼ]я))(?:.*(?<!\w)не\s+(?:прямо\s+)?(?:вказ|згад|запис|зазнач|міст)|.*(?<!\w)(?:нема|відсутн))")
ZI_SLIV = re.compile(r'(?i)зі слів|за словами|со слов|according to (the )?family|family says')
Z_PO_BATKOVI = re.compile(r'(?i)patronymic|по батькові|по-батькові|отчеств')
SYLA = {'': 0, 'patronymic': 1, 'oral': 2, 'document': 3}
CHOL_A = {'Сава', 'Савва', 'Кузьма', 'Микола', 'Ілля', 'Ілько', 'Хома', 'Фома', 'Лука', 'Микита', 'Никита', 'Ярема', 'Сила'}


def riadky(teka, f):
    p = os.path.join(teka, f)
    if not os.path.exists(p): return []
    with open(p, encoding='utf-8-sig', newline='') as d: return [{k: v or '' for k, v in r.items() if k} for r in csv.DictReader(d) if any(v for v in r.values())]


class Sprava:
    def __init__(self, teka):
        self.teka = teka
        self.P = {p['person_id']: p for p in riadky(teka, 'person-register.csv')}
        self.A = {a['artifact_id']: a for a in riadky(teka, 'artifact-register.csv')}
        n = os.path.join(teka, 'derevo-nalashtuvannia.json')
        self.cfg = json.load(open(n, encoding='utf-8')) if os.path.exists(n) else {}
        self.batky = collections.defaultdict(dict)   # дитина -> {батько чи мати: (роль, статус, доказ, пояснення)}
        self.shliub = collections.defaultdict(dict)
        self.docs = {}                               # (дитина, батько чи мати) або (він, вона) -> [номери документів]
        self.rodyna = collections.defaultdict(set)   # брати й сестри
        self.poza = []
        for r in riadky(teka, 'relationship-register.csv'):
            a, b, t, s = r['person_a_id'], r['person_b_id'], r['relationship_type'].strip().lower().replace('_', '-'), r['status'].strip()
            if a == b or a not in self.P or b not in self.P: continue
            if t in ('child-of', 'son-of', 'daughter-of'): a, b, t = b, a, 'parent-of'
            if s == 'contradicted':
                self.poza.append(f'{r["relationship_id"]}: спростовано, не показую'); continue
            D = [x for x in re.split(r'[;,\s]+', r['supporting_artifact_ids']) if x in self.A]
            if t in ('father-of', 'mother-of', 'parent-of'):
                if a in self.batky[b]:      # той самий зв'язок записано двічі: лишається краще доведений
                    st = self.batky[b][a]
                    if SYLA[self.dokaz(r)] < SYLA[st[2]]: self.batky[b][a] = ({'father-of': 'F', 'mother-of': 'M'}.get(t) or st[0], *st[1:]); continue
                    if t == 'parent-of' and st[0]: t = {'F': 'father-of', 'M': 'mother-of'}[st[0]]
                self.docs[b, a] = D
                self.batky[b][a] = ({'father-of': 'F', 'mother-of': 'M'}.get(t, ''), s, self.dokaz(r), r['rationale'])
            elif t in ('sibling-of', 'sibling', 'brother-of', 'sister-of'):
                if s in DOVEDENO: self.rodyna[a].add(b); self.rodyna[b].add(a)
            elif t in ('spouse-of', 'spouse', 'married-to'):
                self.shliub[a][b] = self.shliub[b][a] = (s, self.dokaz(r), r['rationale'])

    def dokaz(self, r):
        """document, oral, patronymic або '' (лише гіпотеза)."""
        s, why = r['status'].strip(), r['rationale']
        if s not in DOVEDENO: return 'patronymic' if Z_PO_BATKOVI.search(why) else ''
        arts = [self.A[x] for x in re.split(r'[;,\s]+', r['supporting_artifact_ids']) if x in self.A]
        dok = any(a['directness'].strip().lower() == 'direct' and not NE_DOK.search(a['source_type']) for a in arts)
        rechennia = re.split(r'[;,.·(]', why); ne = [bool(NE_NAZVANO.match(x) or NE_NAZVANO.search(x)) for x in rechennia]      # «Названо в документі; дівоче прізвище не вказано» доводить, «документ не прямо називає» ні
        if dok and any(NAZVANO.search(x) and not n for x, n in zip(rechennia, ne)): return 'document'
        # документ при зв'язку є, але пояснення каже, що він лише узгоджується з розповіддю
        if ZI_SLIV.search(why) or any(ne): return 'oral'
        if Z_PO_BATKOVI.search(why): return 'patronymic'
        return 'document' if dok else 'oral'

    def pidpys(self, pid): return self.P[pid]['preferred_label'].split(' — ')[0].strip() if pid in self.P else pid

    def imia(self, pid):
        """(ім'я та по батькові, прізвище). Підпис у реєстрі: «Прізвище Ім'я По батькові»; виняток пишуть у derevo-nalashtuvannia.json."""
        if pid in self.cfg.get('imena', {}): return tuple(self.cfg['imena'][pid])
        L = re.sub(r'\(.*?\)|\[.*?\]', ' ', self.pidpys(pid)).split(',')[0]
        L = re.sub(r'\b(бл\.|нар\.|пом\.)\s*\S*', ' ', re.sub(r'[?«»"]', '', L))
        t = [x for x in L.split() if not re.match(r'^[\d.–—-]+$', x) and x not in ('—', '-', ',')]
        if len(t) < 2: return (t[0] if t else '', '')
        if len(t) == 2 and re.search(r'(ович|йович|ич|івна|ївна|вна)$', t[1]): return (' '.join(t), '')   # «Ганна Захарівна» без прізвища
        return (' '.join(t[1:]), t[0])

    def stat(self, pid):
        rol = {v[0] for b in self.batky.values() for p, v in b.items() if p == pid} - {''}
        if rol: return 'M' if 'F' in rol else 'F'
        L = self.pidpys(pid)
        if re.search(r'(ович|евич|йович|ьич|ліч|мич|кич|вич)\b', L): return 'M'
        if re.search(r'(івна|ївна|овна|евна|ична|вна)\b', L): return 'F'
        g = self.imia(pid)[0].split(' ')[0]
        if not g: return 'U'
        return 'M' if g in CHOL_A or not g.endswith(('а', 'я')) else 'F'

    def braty(self, pid):
        """Брати й сестри: записані прямо або через спільного тата чи маму."""
        o = set(self.rodyna.get(pid, ()))
        for b, v in self.batky.get(pid, {}).items():
            if v[2]: o |= {d for d, w in self.batky.items() if d != pid and w.get(b, ('', '', ''))[2]}
        return sorted(o)

    def kola(self):
        """Кола в реєстрі: людина виходить предком самій собі. [[дитина, ..., та сама дитина]]"""
        stan, out = {}, []
        for s in sorted(self.batky):
            if s in stan: continue
            stan[s] = 1; st = [(s, iter(sorted(self.batky[s])))]
            while st:
                b = next(st[-1][1], None)
                if b is None: stan[st.pop()[0]] = 2
                elif stan.get(b) == 1: L = [p for p, _ in st]; out.append(L[L.index(b):] + [b])
                elif b not in stan: stan[b] = 1; st.append((b, iter(sorted(self.batky.get(b, ())))))
        return out

    def brakuie(self, pid):
        """Що треба з'ясувати, перш ніж шукати книгу з його чи її народженням."""
        r = self.P[pid]; v = re.search(r'\b(1[5-9]\d\d|20\d\d)\b', r['birth_estimate'] or '')
        return [n for n, ok in (('рік народження', v), ('село', r['places'].strip()), ('віра', r['confession_or_community_as_recorded'].strip() or (v and int(v[0]) >= 1925))) if not ok]

    def zhyva(self, pid): return not self.P[pid]['living_status'].strip().lower().startswith('deceased')

    def khovaty(self, pid):
        """Кого не показувати чужим: живі, а також ті, про кого невідомо, якщо їм могло б бути менше 110 років."""
        r = self.P[pid]; st = r['living_status'].strip().lower()
        if st.startswith('deceased'): return False
        n = r['birth_estimate'] or ''; v = re.findall(r'\b(?:1[5-9]|20)\d\d\b', n)
        return st == 'living' or not v or bool(re.search(r'(?i)після|пізніше|не раніше|after|>', n)) or int(max(v)) > date.today().year - 110
