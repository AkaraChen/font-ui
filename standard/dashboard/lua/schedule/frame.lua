-- Each response runs to completion before its next sibling. The actual
-- root is an ordinary component. Even its initial constraints come here.
return function(width)
  return Column { Row {active="attach"}, Row {active="root"},
    Row {active="measure"}, Row {active="grant"}, Row {active="draw"} }
end
