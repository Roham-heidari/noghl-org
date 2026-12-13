"""Conservative catalog search over recorded text, not inferred dietary metadata.

Every parsed criterion is required. A lone letter matches inside catalog text;
longer queries use word boundaries, quoted phrases stay adjacent in one field,
and absence requires an explicit absence statement.
Contradictory/uncertain mentions are not evidence that a feature is present. This
cannot certify ingredients, allergens or claims missing from catalog records.

Both databases filter in SQL. SQLite's tiny deterministic scalar functions are
the equivalent of PostgreSQL's translate/regexp_replace, not Python catalog scans.
"""
import re
from dataclasses import dataclass
from decimal import Decimal, localcontext

from django.db.models import F, Func, Q, TextField, Value
from django.db.models.lookups import IRegex


MAX_SEARCH_LENGTH = 100
MAX_SEARCH_TERMS = 8
_FROM = 'يىك\u200c\u00a0٫' + '۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩'
_TO = 'ییک  .' + '01234567890123456789'
_TRANSLATION = str.maketrans(_FROM, _TO)
_MARKS = '[\u064b-\u065f\u0670\u0640]'
_TOKEN = re.compile(r'"[^"]*"|«[^»]*»|“[^”]*”|\d+\.\d+(?:[^\W\d_]+)?|[\w]+|["«»“”]')
_SPACE = r'\s+'
_NO_MATCH = Q(pk__in=[])
# Explicit Arabic/Persian ranges keep boundaries correct even on a PostgreSQL
# database initialized with a C locale, where \w alone can be ASCII-only.
_WORD = r'[\wء-غف-يٮ-ۓۺ-ۼ]'

# These are different ingredient names, not broad matches for an almond query.
_QUALIFIED_INGREDIENTS = {'بادام': ('زمینی', 'هندی')}
# Exact, reviewed culinary forms only. This is not substring matching/stemming:
# in particular شیری is evidence for شیر, while شیرین/شیرینی are not.
_FEATURE_FORMS = (
    ('گردو', 'گردویی', 'گردوی'), ('زعفران', 'زعفرانی'),
    ('دارچین', 'دارچینی'), ('شیر', 'شیری'), ('بادام', 'بادامی'),
)
_PHRASES = (
    ('بادام', 'زمینی'), ('بادام', 'هندی'), ('گل', 'محمدی'),
    ('شیره', 'انگور'), ('شکر', 'افزوده'), ('added', 'sugar'),
)
_NEGATIVE = {'بدون', 'فاقد', 'without', 'no', 'free'}
_POSITIVE = {'حاوی', 'دارای', 'با', 'شامل', 'with', 'contains', 'containing', 'including'}
_CONNECTORS = {'و', 'and'}
_NEGATIVE_PREFIX = r'(?:بدون|فاقد|عاری\s+از|without|no|free\s+(?:of|from)|does\s+not\s+contain|contains\s+no)'
_NEGATIVE_MODIFIER = r'(?:(?:هرگونه|هیچ|گونه|از|مغز|پودر|تکه|any)\s+){0,3}'
# A comma or conjunction keeps a short list in the same assertion. Sentence
# punctuation is deliberately excluded, so separate claims stay independent.
_LIST_SEPARATOR = r'(?:\s*[,،]\s*(?:(?:و|یا|and|or)\s+)?|\s+(?:و|یا|and|or)\s+)'
_NEGATIVE_LIST = rf'(?:{_WORD}+(?:\s+{_WORD}+){{0,2}}{_LIST_SEPARATOR}){{0,3}}'
_COORDINATED_TAIL = rf'(?:{_LIST_SEPARATOR}{_WORD}+(?:\s+{_WORD}+){{0,2}}){{0,3}}'
_UNCERTAIN_PREFIX = r'(?:(?:may|might|could)\s+contain|traces\s+of|(?:ممکن\s+است|شاید|احتمال\s+دارد)\s+(?:حاوی|دارای|شامل)|احتمال\s+وجود)'
_UNCERTAIN_CLAIM_PREFIX = r'(?:(?:may|might|could)\s+be|ممکن\s+است|احتمال\s+دارد|شاید)'
_INGREDIENT_PREFIX = r'(?:حاوی|دارای|شامل|با|وجود|محتویات|مواد\s+(?:اولیه|تشکیل\s+دهنده)|contains|containing|with|ingredients(?:\s+include)?)'
_INGREDIENT_MODIFIER = r'(?:(?:مغز|پودر|تکه|real|natural|whole|ground)\s+){0,2}'
_INGREDIENT_LIST = _NEGATIVE_LIST
# A general recipe can be mentioned before or after its ingredient list.
# Scope it to one sentence so a separate confirmed list still counts.
_SENTENCE_END = r'[.؟!؛;\r\n]'
_TYPICAL_RECIPE = (
    rf'(?:^|{_SENTENCE_END})[^.؟!؛;\r\n]*'
    rf'(?<!{_WORD})(?:معمولا\s+{_INGREDIENT_PREFIX}|در\s+دستور\s+(?:رایج|معمول))(?!{_WORD})'
    r'[^.؟!؛;\r\n]*'
)


def normalize_text(value):
    return re.sub(_MARKS, '', (value or '').translate(_TRANSLATION)).lower()


def search_terms(query):
    """Compatibility helper used to gate empty requests and report bounded terms."""
    text = normalize_text((query or '').strip()[:MAX_SEARCH_LENGTH])
    return list(dict.fromkeys(re.findall(r'[^\W_]+', text)))[:MAX_SEARCH_TERMS]


class SearchNormalize(Func):
    output_field = TextField()
    arity = 1

    def as_sqlite(self, compiler, connection, **extra_context):
        connection.ensure_connection()
        connection.connection.create_function('catalog_search_normalize', 1, normalize_text, deterministic=True)
        sql, params = compiler.compile(self.source_expressions[0])
        return f'catalog_search_normalize({sql})', params

    def as_postgresql(self, compiler, connection, **extra_context):
        sql, params = compiler.compile(self.source_expressions[0])
        return f"LOWER(REGEXP_REPLACE(TRANSLATE(COALESCE({sql}, ''), %s, %s), %s, '', 'g'))", [*params, _FROM, _TO, _MARKS]


class SearchRegexReplace(Func):
    output_field = TextField()
    arity = 2

    def as_sqlite(self, compiler, connection, **extra_context):
        connection.ensure_connection()
        connection.connection.create_function(
            'catalog_search_strip', 2,
            lambda text, pattern: re.sub(pattern, ' ', text or '', flags=re.IGNORECASE),
            deterministic=True,
        )
        expressions = [compiler.compile(item) for item in self.source_expressions]
        return 'catalog_search_strip({}, {})'.format(*(item[0] for item in expressions)), [value for item in expressions for value in item[1]]

    def as_postgresql(self, compiler, connection, **extra_context):
        expressions = [compiler.compile(item) for item in self.source_expressions]
        sql = "REGEXP_REPLACE({}, {}, ' ', 'gi')".format(*(item[0] for item in expressions))
        return sql, [value for item in expressions for value in item[1]]


def normalized_search_field(field):
    return SearchNormalize(F(field))


@dataclass(frozen=True)
class Criterion:
    value: str
    absent: bool = False
    grams: int | None = None
    ingredient: bool = False
    single_letter: bool = False


@dataclass(frozen=True)
class SearchIntent:
    criteria: tuple
    valid: bool = True


def parse_query(query):
    """Parse the supported explicit grammar; never silently drop extra criteria."""
    query = (query or '').strip()
    if len(query) > MAX_SEARCH_LENGTH:
        return SearchIntent((), False)
    text = normalize_text(query).strip()
    if len(text) == 1 and text.isalpha():
        return SearchIntent((Criterion(text, single_letter=True),))
    tokens = _TOKEN.findall(text)
    criteria = []
    index = 0
    carry_absence = False
    carry_ingredient = False
    while index < len(tokens):
        token = tokens[index]
        if token in _CONNECTORS:
            if (not criteria or index + 1 == len(tokens)
                    or tokens[index + 1] in _CONNECTORS):
                return SearchIntent((), False)
            carry_absence = criteria[-1].absent
            carry_ingredient = criteria[-1].ingredient
            index += 1
            continue
        absent = carry_absence
        ingredient = carry_ingredient
        carry_absence = False
        carry_ingredient = False
        if token in _NEGATIVE | _POSITIVE | {'عاری'}:
            absent = token in _NEGATIVE | {'عاری'}
            ingredient = token in _POSITIVE
            index += 1
            if token in {'free', 'عاری'} and index < len(tokens) and tokens[index] in {'of', 'from', 'از'}:
                index += 1
            if index >= len(tokens) or tokens[index] in _NEGATIVE | _POSITIVE | _CONNECTORS:
                return SearchIntent((), False)
            token = tokens[index]
        # A missing quote must not silently turn an exact phrase into loose words.
        if token in {'"', '«', '»', '“', '”'}:
            return SearchIntent((), False)
        if token.startswith(('"', '«', '“')):
            words = re.findall(r'[^\W_]+', token[1:-1])
            if not words:
                return SearchIntent((), False)
            value = ' '.join(words)
            index += 1
        else:
            value = token
            index += 1
            for phrase in _PHRASES:
                if value == phrase[0] and tokens[index:index + len(phrase) - 1] == list(phrase[1:]):
                    value = ' '.join(phrase)
                    index += len(phrase) - 1
                    break
        grams = None
        weight = re.fullmatch(r'(\d+(?:\.\d+)?)(گرم|گرمی|g|grams?|kg|کیلوگرم)?', value)
        if weight:
            unit = weight[2]
            if not unit and index < len(tokens) and tokens[index] in {'گرم', 'گرمی', 'g', 'gram', 'grams', 'kg', 'کیلوگرم'}:
                unit = tokens[index]
                index += 1
            if unit:
                # Keep even long fractional requests exact before validating
                # whole grams; Decimal's default precision can round them.
                with localcontext() as context:
                    context.prec = MAX_SEARCH_LENGTH + 4
                    amount = Decimal(weight[1]) * (1000 if unit in {'kg', 'کیلوگرم'} else 1)
                if absent or amount != amount.to_integral_value() or amount <= 0 or amount > 2147483647:
                    return SearchIntent((), False)
                grams = int(amount)
        if (index < len(tokens) and tokens[index] in {'free', 'دار'}
                and not (tokens[index] == 'free' and tokens[index + 1:index + 2] in (['of'], ['from']))):
            absent = tokens[index] == 'free'
            ingredient = tokens[index] == 'دار'
            index += 1
        if grams is not None and absent:
            return SearchIntent((), False)
        criterion = Criterion(value, absent, grams, ingredient)
        if criterion not in criteria:
            criteria.append(criterion)
        if len(criteria) > MAX_SEARCH_TERMS:
            return SearchIntent((), False)
    return SearchIntent(tuple(criteria), bool(criteria))


def _feature_body(value):
    forms = next((forms for forms in _FEATURE_FORMS if value in forms), (value,))
    body = '(?:' + '|'.join(_SPACE.join(re.escape(word) for word in form.split()) for form in forms) + ')'
    canonical = forms[0]
    if canonical in _QUALIFIED_INGREDIENTS:
        suffixes = '|'.join(map(re.escape, _QUALIFIED_INGREDIENTS[canonical]))
        body += rf'(?!\s+(?:{suffixes})(?!{_WORD}))'
    return body


def feature_pattern(value):
    return rf'(?<!{_WORD}){_feature_body(value)}(?!{_WORD})'


def absence_pattern(value, *, broad=False):
    body = _feature_body(value)
    # "No added sugar" does not establish "sugar-free". Still remove that
    # qualified negative mention when checking positive evidence for sugar.
    modifier = _NEGATIVE_MODIFIER
    if broad:
        modifier += r'(?:(?:added|افزودن|اضافه|استفاده\s+از)\s+)?'
    elif value == 'شکر':
        body += rf'(?!\s+(?:افزوده|اضافه)(?!{_WORD}))'
    prefix = rf'{_NEGATIVE_PREFIX}\s+{modifier}{_NEGATIVE_LIST}{body}'
    suffix = rf'{body}(?:(?:\s*-\s*|\s+)free|\s+(?:ندارد|نیست))'
    return rf'(?<!{_WORD})(?:{prefix}|{suffix})(?!{_WORD})(?!\s+(?:نیست|نبود|نبوده))'


def _disputed_absence_pattern(value):
    body = _feature_body(value)
    prefix = rf'{_NEGATIVE_PREFIX}\s+{_NEGATIVE_MODIFIER}{_NEGATIVE_LIST}{body}'
    double_negative = rf'{prefix}{_COORDINATED_TAIL}\s+(?:نیست|نبود|نبوده|نمی\s+باشد)'
    not_free = rf'not\s+(?:a\s+)?{body}(?:\s*-\s*|\s+)free'
    not_without = rf'not\s+{prefix}'
    return rf'(?<!{_WORD})(?:{double_negative}|{not_free}|{not_without})(?!{_WORD})'


def _direct_negation_pattern(value):
    # Only adjacent, explicit negation. "Not only organic" stays positive.
    prefix = r'(?:not\s+(?:(?:a|an)\s+)?|non[\s-]+|غیر\s+)'
    return rf'(?<!{_WORD}){prefix}{_feature_body(value)}(?!{_WORD})'


def _nonpositive_pattern(value):
    uncertain = rf'(?<!{_WORD}){_UNCERTAIN_PREFIX}\s+{_INGREDIENT_LIST}{_INGREDIENT_MODIFIER}{_feature_body(value)}(?!{_WORD})'
    uncertain_claim = rf'(?<!{_WORD}){_UNCERTAIN_CLAIM_PREFIX}\s+(?:(?:a|an)\s+)?{_INGREDIENT_LIST}{_feature_body(value)}(?!{_WORD})'
    return rf'(?:{_disputed_absence_pattern(value)}|{_direct_negation_pattern(value)}|{absence_pattern(value, broad=True)}|{uncertain}|{uncertain_claim})'


def _uncertain_absence_pattern(value):
    return rf'(?<!{_WORD}){_UNCERTAIN_CLAIM_PREFIX}\s+(?:(?:a|an)\s+)?{_INGREDIENT_LIST}{absence_pattern(value)}'


def _ingredient_pattern(value, *, recorded=False):
    body = _feature_body(value)
    # "With almond flavor" is not a recorded claim that it contains almonds.
    not_flavor = rf'(?![\s-]+(?:flavou?r(?:ed|ing)?|extract|essence|aroma)(?!{_WORD}))'
    prefixed = rf'(?<!{_WORD}){_INGREDIENT_PREFIX}\s*[:：]?\s+{_INGREDIENT_LIST}{_INGREDIENT_MODIFIER}{body}(?!{_WORD}){not_flavor}'
    if not recorded:
        return prefixed
    # A dedicated ingredients field already supplies the ingredient assertion.
    # Match bare list items, but do not turn "اسانس بادام" into actual almonds.
    item_start = r'(?:^|[\r\n,،;؛]|\s+(?:و|and)\s+)'
    listed = rf'{item_start}\s*{_INGREDIENT_MODIFIER}{body}(?!{_WORD}){not_flavor}'
    return rf'(?:{prefixed}|{listed})'


def _any_regex(fields, pattern):
    condition = Q(pk__in=[])
    for field in fields:
        condition |= Q(**{f'{field}__iregex': pattern})
    return condition


def criterion_condition(criterion, *fields, ingredient_fields=()):
    """Feature evidence in the database, excluding negated/uncertain mentions."""
    if criterion.single_letter:
        condition = Q(pk__in=[])
        for field in fields:
            condition |= Q(**{f'{field}__icontains': criterion.value})
        return condition
    if criterion.grams is not None:
        return _NO_MATCH
    absent = _any_regex(fields, absence_pattern(criterion.value))
    # Remove only a negated mention, preserving separate positive mentions and
    # contradictions in the same field. All regex source is bounded and escaped.
    positive = Q(pk__in=[])
    ignored = _nonpositive_pattern(criterion.value)
    if criterion.ingredient:
        ignored = rf'(?:{_TYPICAL_RECIPE}|{ignored})'
    for field in fields:
        cleaned = SearchRegexReplace(F(field), Value(ignored))
        # Django accepts a conditional lookup expression directly inside Q.
        pattern = (_ingredient_pattern(criterion.value, recorded=field in ingredient_fields)
                   if criterion.ingredient else feature_pattern(criterion.value))
        match = Q(IRegex(cleaned, pattern))
        match |= Q(IRegex(cleaned, rf'(?<!{_WORD}){_feature_body(criterion.value)}\s*دار(?!{_WORD})'))
        # A recipe can help a shopper find the product by name, but cannot
        # establish that this particular product contains an ingredient.
        if criterion.ingredient and field in ingredient_fields:
            match &= Q(ingredients_partial=False)
        positive |= match
    if criterion.absent:
        return (absent & ~positive
                & ~_any_regex(fields, _disputed_absence_pattern(criterion.value))
                & ~_any_regex(fields, _uncertain_absence_pattern(criterion.value)))
    return positive & ~absent & ~_any_regex(fields, _direct_negation_pattern(criterion.value))


def search_condition(query, *fields):
    intent = parse_query(query)
    if not intent.valid:
        return _NO_MATCH
    condition = Q()
    for criterion in intent.criteria:
        condition &= criterion_condition(criterion, *fields)
    return condition
