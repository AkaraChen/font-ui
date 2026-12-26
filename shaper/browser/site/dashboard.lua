-- Only this file changes when a page or its data changes.
local metrics = {
  { "Total Revenue",
    { "$1,250.00", "+12.5%", "Trending up this month" },
    { "$1,111.11", "-3.8%", "Revenue dipped slightly" } },
  { "New Customers",
    { "1,234", "-20%", "Acquisition slowed" },
    { "1,543", "+8.1%", "More signups" } },
  { "Active Accounts",
    { "45,678", "+12.5%", "Strong user retention" },
    { "40,603", "+5.2%", "Steady account growth" } },
  { "Growth Rate",
    { "4.5%", "+4.5%", "Growth above target" },
    { "4.3%", "-2.3%", "Growth below target" } },
}

local function Metric(props, key)
  local previous = false
  local toggle = Action(key, function() previous = not previous end)
  local function card()
    local value, change, summary = table.unpack(props[previous and 3 or 2])
    local trend = change:sub(1,1) == "-" and "down" or "up"
    local title = Text(props[1], "muted")
    title.grow = true
    local period = previous and "November vs. October" or "December vs. November"
    return Column {
      onClick = toggle, label = table.concat({props[1], value, change, period}, ", "),
      padding = 22, radius = 14, shadow = true, fill = "paper",
      border = previous and "accent" or "border",
      Row { gap = 6, title,
        Row { gap = 4, px = 9, py = 4, radius = 12, border = "border",
          Icon(trend), Text(change, "badge") } },
      Space(3),
      Text(value, "large"),
      Space(23),
      Row { gap = 7, Text(summary, "medium"), Icon(trend) },
      Space(5),
      Text(period, "muted"),
    }
  end
  return { render = card, previous = function() return previous end,
           select = function(value) previous = value end }
end

local cards = {}
local keys = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
for i, props in ipairs(metrics) do cards[i] = Metric(props, keys:sub(i,i)) end

local function allPrevious()
  for _, card in ipairs(cards) do
    if not card.previous() then return false end
  end
  return true
end
local changePeriod = Action("p", function()
  local previous = not allPrevious()
  for _, card in ipairs(cards) do card.select(previous) end
end)

local folded, mobileOpen = false, false
local fold = Action("s", function() folded = not folded end)
local mobile = Action("m", function() mobileOpen = not mobileOpen end)

local function Sidebar(compact)
  local function link(icon, name, current)
    return Row { gap = 10, px = 11, height = 34, radius = 7,
      fill = current and "tint" or nil,
      Icon(icon), not compact and Text(name, current and "medium" or "body") or nil }
  end
  local function section(name)
    if compact then return Column { height = 1, fill = "border" } end
    return Row { height = 30, px = 11, Text(name, "small") }
  end
  return Column { width = compact and 56 or 248, fill = "panel", stretch = true,
    Row { height = 56, px = 20, gap = 10, Icon("orbit"),
      not compact and Text("Acme Inc.", "brand") or nil },
    Column { height = 1, fill = "border" },
    Column { padding = 9, gap = 3,
      section("Home"), link("gauge", "Dashboard", true),
      link("list", "Lifecycle"), link("bars", "Analytics"),
      link("folder", "Projects"), link("users", "Team"),
      Space(14), section("Documents"), link("database", "Data Library"),
      link("file", "Reports"), link("more", "More") },
    Space(),
    Row { px = compact and 12 or 18, height = 72, gap = 11,
      Row { fill = "tint", radius = 16, px = 7, width = 32, height = 32, Text("CN", "badge") },
      not compact and Column { Text("shadcn", "medium"), Text("m@example.com", "small") } or nil },
  }
end

local function Header(narrow, small)
  local nextPeriod = allPrevious() and "This month" or "Last month"
  local expanded = (narrow and mobileOpen) or (not narrow and not folded)
  return Column {
    Row { height = 56, px = small and 8 or 16, gap = small and 5 or 10,
      Row { onClick = narrow and mobile or fold,
        label = expanded and "Collapse sidebar" or "Expand sidebar",
        px = 10, height = 36, fill = "paper", radius = 8, Icon("panel") },
      Column { width = 1, height = 16, fill = "border" },
      Text("Dashboard", "title"), Space(),
      Row { onClick = changePeriod, label = "Show all: " .. nextPeriod,
        fill = "ink", radius = 8, height = 32, gap = 7, px = 11,
        Icon("calendar"), not small and Text(nextPeriod, "inverse") or nil },
    },
    Column { height = 1, fill = "border" },
  }
end

return function(view)
  local narrow = view.width < 720
  local show = not narrow or mobileOpen
  local inset = view.width < 480 and 12 or 24
  local grid = Grid { min = 262, max = 4, balance = true, padding = inset, gap = 16 }
  for _, card in ipairs(cards) do table.insert(grid, card.render()) end
  local page = Row { height = view.height }
  if show then
    table.insert(page, Sidebar(narrow or folded))
    table.insert(page, Column { width = 1, fill = "border", stretch = true })
  end
  table.insert(page, Column { grow = true, stretch = true, Header(narrow, view.width < 380), grid })
  return page
end
