"""Positive and negative cases for the reference grammar validator."""

import unittest

from hurosparse import HurosSyntaxError, parse_source, parse_statements

SEED = '''function string x(string name) comment expected to return a string
    return "Hello {name}"

function main() comment infered
    print(x("huros"))
'''


class AcceptedPrograms(unittest.TestCase):
    def test_seed_sample(self):
        parse_source(SEED)

    def test_three_comment_forms(self):
        parse_source(
            "comment This is a single line comment\n\n"
            "comment\n    This is a comment that\n    takes multiple lines\n\n"
            "function integer one() comment trailing text after a signature\n"
            "    return 1\n"
        )

    def test_comment_inside_block_and_brackets(self):
        parse_source(
            "function integer total(integer a, integer b)\n"
            "    comment\n"
            "        explains the sum\n"
            "    constant sum = add(\n"
            "        a, comment first operand\n"
            "        comment a full-line comment inside brackets\n"
            "        b\n"
            "    )\n"
            "    return sum\n"
        )

    def test_operator_continuation(self):
        parse_source(
            "function integer total(integer a, integer b, integer c)\n"
            "    return a +\n"
            "            b +\n"
            "            c\n"
        )

    def test_documentation_attaches_to_declaration(self):
        parse_source(
            "documentation\n"
            "    Returns the greeting for a name.\n"
            "    parameter name the person to greet\n"
            "export function string greet(string name)\n"
            "    return \"Hello {name}\"\n"
        )

    def test_generic_function_and_structure(self):
        parse_source(
            "structure pair of (A, B)\n"
            "    export A first\n"
            "    export B second\n\n"
            "function T largest(view of T items) where T is ordered\n"
            "    variable best = items[0]\n"
            "    for item in items\n"
            "        if item > best\n"
            "            best = item\n"
            "    return best\n"
        )

    def test_modes_and_markers(self):
        parse_source(
            "function grow(edit list of integer items, take Buffer extra) fails memory.outofmemory\n"
            "    try items.append(4)\n"
            "    consume(move extra)\n"
            "    constant first = read items[0]\n"
            "    constant slot = edit items[1]\n"
            "    slot = 9\n"
        )

    def test_match_with_else_and_guards(self):
        parse_statements(
            "match shape\n"
            "    case circle(radius) if radius > 0.0\n"
            "        print(\"circle\")\n"
            "    case square(side) or cube(side)\n"
            "        print(\"square\")\n"
            "    case 0 to 9\n"
            "        pass\n"
            "    else\n"
            "        pass\n"
        )

    def test_interpolation_with_format_and_nested_string(self):
        parse_statements('print("{count as hex width 8 zeropad} items: {strings.join(names, ", ")}")\n')

    def test_fallback_forms(self):
        parse_statements(
            "constant count = parse(text) else 0\n"
            "constant entry = table.find(key) else return\n"
            "constant value = must table.find(key)\n"
        )

    def test_repeat_until(self):
        parse_statements("repeat\n    status = device.poll()\nuntil status.ready\n")

    def test_labels(self):
        parse_statements(
            "for row in grid as outer\n"
            "    for cell in row\n"
            "        if cell == 0\n"
            "            break outer\n"
        )

    def test_unchecked_block(self):
        parse_statements('unchecked "the address comes from the device tree"\n    register.store(1)\n')

    def test_pragmas(self):
        parse_source(
            "pragma module checks forbid bounds\n\n"
            "import simd\n\n"
            "pragma inline always\n"
            "pragma targetfeature \"avx2\"\n"
            "function float32 dot(view of float32 a, view of float32 b)\n"
            "    pragma floatingpoint relaxed\n"
            "    variable total = 0.0\n"
            "    return total\n"
        )

    def test_checks_pragma_accepts_must_kind(self):
        # Regression: `must` is a keyword, and the check kind of the same name must still parse.
        parse_source(
            "pragma checks forbid bounds must\n"
            "function integer first(view of integer numbers)\n"
            "    return numbers[0]\n"
        )

    def test_conditional_import(self):
        parse_source(
            "pragma when target.hosted\n"
            "import filesystem\n"
            "import memory\n\n"
            "pragma when target.hosted\n"
            "function boolean present(string path)\n"
            "    return true\n"
        )

    def test_conditional_compilation(self):
        parse_source(
            "pragma when target.os == linux and target.pointerbits == 64\n"
            "function integer pagesize()\n"
            "    return 4096\n"
        )

    def test_anonymous_function(self):
        parse_statements("sort(edit people, function(a, b) a.age < b.age)\n")

    def test_tuple_index_after_dot(self):
        parse_statements("constant total = pair.0 + pair.1\n")

    def test_empty_block_uses_pass(self):
        parse_source("function idle()\n    pass\n")

    def test_aliases(self):
        parse_source("struct point\n    int32 x\n    uint8 y\n")


class RejectedPrograms(unittest.TestCase):
    def assertRejected(self, source, code, statements=False):
        with self.assertRaises(HurosSyntaxError) as raised:
            (parse_statements if statements else parse_source)(source)
        self.assertEqual(raised.exception.code, code, str(raised.exception))

    def test_tab_indentation(self):
        self.assertRejected("function f()\n\treturn\n", "H0002")

    def test_wrong_indent_width(self):
        self.assertRejected("function f()\n  return\n", "H0003")

    def test_empty_trailing_comment(self):
        self.assertRejected("function f() comment\n    return\n", "H0004")

    def test_mixed_logic(self):
        self.assertRejected("constant x = a and b or c\n", "H0102", statements=True)

    def test_chained_comparison(self):
        self.assertRejected("constant x = a < b < c\n", "H0103", statements=True)

    def test_mixed_bitwise_arithmetic(self):
        self.assertRejected("constant x = a + b << 2\n", "H0104", statements=True)

    def test_mixed_bitwise_families(self):
        self.assertRejected("constant x = a & b | c\n", "H0104", statements=True)

    def test_unescaped_brace(self):
        self.assertRejected('constant x = "a } b"\n', "H0015", statements=True)

    def test_reserved_word_as_name(self):
        self.assertRejected("constant match = 1\n", "H0101", statements=True)

    def test_leading_zero(self):
        self.assertRejected("constant x = 007\n", "H0010", statements=True)

    def test_unknown_format_word(self):
        self.assertRejected('print("{x as shiny}")\n', "H0019", statements=True)

    def test_symbols_not_operators(self):
        self.assertRejected("constant x = a ? b\n", "H0011", statements=True)

    def test_module_pragma_out_of_place(self):
        self.assertRejected("function f()\n    pragma module checks forbid\n    pass\n", "H0101")

    def test_complement_in_arithmetic(self):
        self.assertRejected("constant x = ~a + b\n", "H0104", statements=True)

    def test_negation_in_bitwise(self):
        self.assertRejected("constant x = -a & b\n", "H0104", statements=True)

    def test_negation_of_complement(self):
        self.assertRejected("constant x = -~a\n", "H0104", statements=True)

    def test_width_with_leading_zero_is_a_name(self):
        parse_statements("constant int08 = 1\n")

    def test_width_out_of_range_is_a_name(self):
        parse_statements("constant uint256 = 1\nconstant int1 = 2\n")

    def test_float_pattern(self):
        self.assertRejected("match x\n    case 1.5\n        pass\n    else\n        pass\n", "H0101", statements=True)


class OperatorFamilies(unittest.TestCase):
    def test_negative_literal_in_bitwise(self):
        parse_statements("constant x = mask & -1\n")

    def test_parenthesized_mixing(self):
        parse_statements("constant x = (~a) + b\nconstant y = (-a) & b\n")

    def test_member_numbers(self):
        parse_statements("constant x = pair.0.1\n")

    def test_deferred_assignment(self):
        parse_statements("defer count += 1\nconstant x = 1\n")

    def test_float_alias(self):
        parse_statements("constant float x = 1.5\n")

    def test_underscore_identifiers(self):
        parse_statements("constant _ = 1\nconstant __1 = 2\n")


if __name__ == "__main__":
    unittest.main()
