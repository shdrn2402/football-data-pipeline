{# The words of a player name, lowercased and without accents or initials. #}
{% macro name_words(name) -%}
arrayFilter(
    word -> lengthUTF8(word) > 1,
    splitByWhitespace(replaceRegexpAll(
        replaceRegexpAll(
            lowerUTF8(normalizeUTF8NFKD(decodeHTMLComponent({{ name }}))),
            '\\p{Mn}|\'', ''
        ),
        '[-.]', ' '
    ))
)
{%- endmacro %}
