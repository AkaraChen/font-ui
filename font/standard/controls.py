"""Additional scalar properties of the flow display list.

Their position is the wire ID. As with padding, a property is only a field
inside a constructor. Its value is an evaluated Lua expression.
"""

PROPERTIES = """
port slot px py wide high grow stretch grid outline shadow icon minWidth maxWidth
above below viewport inset channel initial listen toggle choose push pop all
visible hidden active inactive item source column summary series axis
stroke swatch labelFrom dataKey tag align bind rowFill breakAt cap selectBy divisor shift curve guides
""".split()
