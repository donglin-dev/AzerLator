local _, private = ...

local channels = {
    CHAT_MSG_SAY = 1,
    CHAT_MSG_YELL = 2,
    CHAT_MSG_PARTY = 3,
    CHAT_MSG_PARTY_LEADER = 3,
    CHAT_MSG_RAID = 4,
    CHAT_MSG_RAID_LEADER = 4,
    CHAT_MSG_INSTANCE_CHAT = 5,
    CHAT_MSG_INSTANCE_CHAT_LEADER = 5,
    CHAT_MSG_WHISPER = 6,
    CHAT_MSG_WHISPER_INFORM = 6,
    CHAT_MSG_GUILD = 9,
    CHAT_MSG_GUILD_DISCORD = 9,
    CHAT_MSG_OFFICER = 10,
    CHAT_MSG_RAID_WARNING = 11,
    CHAT_MSG_EMOTE = 13,
    CHAT_MSG_BN_WHISPER = 14,
    CHAT_MSG_BN_WHISPER_INFORM = 14,
    CHAT_MSG_COMMUNITIES_CHANNEL = 15,
}

local incomingWhispers = {CHAT_MSG_WHISPER = true, CHAT_MSG_BN_WHISPER = true}
local outgoingWhispers = {CHAT_MSG_WHISPER_INFORM = true, CHAT_MSG_BN_WHISPER_INFORM = true}
local officialChannel = 128
local ownMessage = 64
local unknownInputState = 255
local tooManyWindows = 255
local maxGameWindows = 8
local maxTabs = 16
local targetLimit = 512
local openPattern = "open (%x+) (%d+) (%x+) (%a+)$"
local wideColumns, columnStep, cellSize, inset, border = 96, 8, 2, 8, 3
local pageArrowLeftOfCenter = 623
local sizes = {
    small = {index = 0, retention = 10, limit = 512, narrowColumns = 32},
    medium = {index = 1, retention = 30, limit = 1024, narrowColumns = 48},
    large = {index = 2, retention = 60, limit = 2048},
}
local positions = {bottomright = "BOTTOMRIGHT", bottomleft = "BOTTOMLEFT"}
local borderLayers = {
    {inset = 0, red = 0xC9, green = 0xA8, blue = 0x6A},
    {inset = 1, red = 0x4A, green = 0x31, blue = 0x19},
    {inset = border, red = 0x1A, green = 0x11, blue = 0x09},
}
local panelSlots = {"left", "center", "right", "doublewide", "fullscreen"}
local namedWindows = {"WorldMapFrame", "GameMenuFrame", "SettingsPanel", "ContainerFrameCombinedBags"}
for index = 1, 13 do table.insert(namedWindows, "ContainerFrame" .. index) end
for index = 1, 4 do table.insert(namedWindows, "StaticPopup" .. index) end

local frame = CreateFrame("Frame", nil, UIParent)
frame:SetFrameStrata("TOOLTIP")
frame:SetFrameLevel(100)
local borderTextures = {}
for sublevel, layer in ipairs(borderLayers) do
    local texture = frame:CreateTexture(nil, "BACKGROUND", nil, sublevel - 1)
    texture:SetColorTexture(layer.red / 255, layer.green / 255, layer.blue / 255)
    borderTextures[sublevel] = texture
end

local function isRestricted(value)
    return issecretvalue and issecretvalue(value)
end

local session, sessionHex, activeFrame, tabID = nil, nil, nil, 0
local epoch, epochStart, sequence = 0, 0, 0
local messages, messageBytes = {}, 0
local recentLines, seenLines = {}, {}
local targets, targetNumbers = {}, {}
local tiles, visibleTiles = {}, 0
local chosenSize, size, position = sizes.medium, sizes.medium, "bottomleft"
local narrow, columns = false, wideColumns
local inputState = unknownInputState
local windowSection = string.char(0)
local categoryID
local xUnit, yUnit
local dirty, layoutDirty = true, true
local hooked = setmetatable({}, {__mode = "k"})

local function uint16(value)
    return string.char(math.floor(value / 256), value % 256)
end

local function uint32(value)
    return uint16(math.floor(value / 65536)) .. uint16(value % 65536)
end

local function checksum(payload)
    local a, b = 1, 0
    for index = 1, #payload do
        a = (a + string.byte(payload, index)) % 65521
        b = (b + a) % 65521
    end
    return uint16(b) .. uint16(a)
end

local function readAddonVersion()
    local read = C_AddOns and C_AddOns.GetAddOnMetadata or GetAddOnMetadata
    local text = read and read("AzerLator", "Version")
    if type(text) ~= "string" or isRestricted(text) then return uint16(0) end
    local major, minor, patch = text:match("^(%d+)%.(%d+)%.(%d+)$")
    major, minor, patch = tonumber(major), tonumber(minor), tonumber(patch)
    if not major or major > 15 or minor > 63 or patch > 63 then return uint16(0) end
    return uint16(major * 4096 + minor * 64 + patch)
end

local addonVersion = readAddonVersion()

local function fitBorder()
    local rows = math.max(1, math.ceil(visibleTiles / columns))
    frame:SetSize((columns * cellSize + 2 * border) * xUnit, (rows * cellSize + 2 * border) * yUnit)
end

local function positionTile(tile, index)
    local column = (index - 1) % columns
    local row = math.floor((index - 1) / columns)
    local y = (inset + border + cellSize + row * cellSize) * yUnit
    tile:ClearAllPoints()
    if position == "bottomleft" then
        tile:SetPoint("TOPLEFT", UIParent, "BOTTOMLEFT", (inset + border + column * cellSize) * xUnit, y)
    else
        tile:SetPoint("TOPLEFT", UIParent, "BOTTOMRIGHT", -(inset + border + (columns - column) * cellSize) * xUnit, y)
    end
    tile:SetSize(cellSize * xUnit, cellSize * yUnit)
end

local function layout()
    local corner = positions[position]
    local horizontal = position == "bottomleft" and inset or -inset
    frame:ClearAllPoints()
    frame:SetPoint(corner, UIParent, corner, horizontal * xUnit, inset * yUnit)
    fitBorder()
    for index, texture in ipairs(borderTextures) do
        local gap = borderLayers[index].inset
        texture:ClearAllPoints()
        texture:SetPoint("TOPLEFT", frame, "TOPLEFT", gap * xUnit, -gap * yUnit)
        texture:SetPoint("BOTTOMRIGHT", frame, "BOTTOMRIGHT", -gap * xUnit, gap * yUnit)
    end
    for index, tile in ipairs(tiles) do positionTile(tile, index) end
end

local function setTile(index, digit)
    local tile = tiles[index]
    if not tile then
        tile = frame:CreateTexture(nil, "OVERLAY")
        tiles[index] = tile
        positionTile(tile, index)
    end
    if tile.value ~= digit then
        tile:SetColorTexture(math.floor(digit / 4), math.floor(digit / 2) % 2, digit % 2)
        tile.value = digit
    end
    if index > visibleTiles then
        tile:Show()
    end
end

local function drawBits(data)
    local count = math.ceil(#data * 8 / 3)
    for start = 1, #data, 3 do
        local first, second, third = string.byte(data, start, start + 2)
        local value = first * 65536 + (second or 0) * 256 + (third or 0)
        local base = (start - 1) / 3 * 8
        for place = 1, 8 do
            local index = base + place
            if index > count then break end
            setTile(index, math.floor(value / 8 ^ (8 - place)) % 8)
        end
    end
    for index = count + 1, visibleTiles do tiles[index]:Hide() end
    local rowsChanged = math.ceil(count / columns) ~= math.ceil(visibleTiles / columns)
    visibleTiles = count
    if rowsChanged then fitBorder() end
end

local function dropOldMessages()
    local now = GetTime()
    local dropped = false
    while messages[1] and (now - messages[1].addedAt > size.retention or messageBytes > size.limit) do
        messageBytes = messageBytes - #table.remove(messages, 1).data
        dropped = true
    end
    return dropped
end

local function applyShape()
    local shown = chosenSize
    if narrow and not shown.narrowColumns then shown = sizes.medium end
    local width = narrow and shown.narrowColumns or wideColumns
    if shown ~= size or width ~= columns then
        size, columns = shown, width
        layoutDirty, dirty = true, true
    end
end

local function isChatEditBox(focus)
    if ChatEdit_GetActiveWindow and focus == ChatEdit_GetActiveWindow() then return true end
    local name = type(focus.GetName) == "function" and focus:GetName()
    return type(name) == "string" and not isRestricted(name) and name:match("^ChatFrame%d+EditBox$") ~= nil
end

local function currentInputState()
    local focus = GetCurrentKeyBoardFocus and GetCurrentKeyBoardFocus()
    if focus == nil then
        for index = 1, 4 do
            local popup = _G["StaticPopup" .. index]
            if type(popup) == "table" and type(popup.IsVisible) == "function" and popup:IsVisible() then return 3 end
        end
        return 0
    end
    if type(focus) ~= "table" then return unknownInputState end
    if not isChatEditBox(focus) then return 3 end
    local text = type(focus.GetText) == "function" and focus:GetText()
    if isRestricted(text) or type(text) ~= "string" then return unknownInputState end
    if text == "" then return 1 end
    return text:match("^/azerlator " .. openPattern) and 4 or 2
end

local function paint()
    local screenWidth, screenHeight = GetPhysicalScreenSize()
    if screenWidth <= 0 or screenHeight <= 0 then return end
    local widthUnit, heightUnit = UIParent:GetWidth() / screenWidth, UIParent:GetHeight() / screenHeight
    if widthUnit <= 0 or heightUnit <= 0 then return end
    local wideFrameRight = inset + wideColumns * cellSize + 2 * border
    local tooNarrow = (UIParent:GetWidth() / 2 - pageArrowLeftOfCenter) / widthUnit < wideFrameRight
    if tooNarrow ~= narrow then
        narrow = tooNarrow
        applyShape()
    end
    if widthUnit ~= xUnit or heightUnit ~= yUnit or layoutDirty then
        xUnit, yUnit = widthUnit, heightUnit
        layoutDirty = false
        layout()
    end
    if dropOldMessages() then dirty = true end
    local state = currentInputState()
    if state ~= inputState then
        inputState = state
        dirty = true
    end
    if not dirty then return end
    local records = {}
    for index, message in ipairs(messages) do records[index] = message.data end
    local payload = session .. uint32(epoch) .. string.char(tabID) .. uint32(epochStart) .. uint32(sequence)
        .. string.char(inputState, size.index) .. addonVersion .. windowSection .. table.concat(records)
    local shape = (columns / columnStep - 1) * 4096
    drawBits("AZL5" .. uint16(shape + #payload) .. checksum(payload) .. payload)
    dirty = false
end

local function startEpoch()
    epoch = epoch + 1
    epochStart = sequence
    messages, messageBytes = {}, 0
    dirty = true
end

local function updateActiveFrame()
    local selected = GENERAL_CHAT_DOCK and FCFDock_GetSelectedWindow(GENERAL_CHAT_DOCK)
    local selectedID = selected and selected:IsVisible() and selected:GetID()
    if type(selectedID) ~= "number" or selectedID < 1 or selectedID > 255 then
        selected, selectedID = nil, 0
    end
    if selected ~= activeFrame or selectedID ~= tabID then
        activeFrame, tabID = selected, selectedID
        startEpoch()
    end
end

local function isReadableString(value)
    return not isRestricted(value) and type(value) == "string" and value ~= ""
end

local function isReadableNumber(value)
    return not isRestricted(value) and type(value) == "number"
end

local function newLine(lineID)
    if isRestricted(lineID) or type(lineID) ~= "number" or lineID <= 0 or seenLines[lineID] then
        return false
    end
    if C_ChatInfo.IsChatLineCensored(lineID) then return false end
    seenLines[lineID] = true
    table.insert(recentLines, lineID)
    if #recentLines > 128 then seenLines[table.remove(recentLines, 1)] = nil end
    return true
end

local tradeZoneChannelID = 2

local function numberedChannel(zoneChannelID, channelIndex)
    if isRestricted(zoneChannelID) or type(zoneChannelID) ~= "number" or zoneChannelID < 0 then return end
    if isRestricted(channelIndex) or type(channelIndex) ~= "number" or channelIndex <= 0 then return end
    if zoneChannelID == tradeZoneChannelID then return 8 + officialChannel end
    if zoneChannelID > 0 and C_ChatInfo.GetGeneralChannelLocalID
        and channelIndex == C_ChatInfo.GetGeneralChannelLocalID() then
        return 7 + officialChannel
    end
    if zoneChannelID > 0 then return 12 + officialChannel end
    return 12
end

local function visibleText(body)
    body = body:gsub("|H[^|\r\n]+|h(.-)|h", "%1")
    body = body:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")
    body = body:gsub("|T[^|\r\n]*|t", ""):gsub("|A[^|\r\n]*|a", "")
    return body:match("^%s*(.-)%s*$")
end

local function encodeRecord(channel, sender, body)
    if #sender > 255 or 4 + #sender + #body > size.limit then
        return string.char(0, 0, 0, 0)
    end
    return string.char(channel, #sender) .. uint16(#body) .. sender .. body
end

local function hexadecimal(data)
    return (data:gsub(".", function(character) return string.format("%02x", string.byte(character)) end))
end

local function readableNumber(value)
    return isReadableNumber(value) and value or nil
end

local function battleNetName(account)
    local read = C_BattleNet and C_BattleNet.GetAccountInfoByID
    if not read or not isReadableNumber(account) or account == 0 then return end
    local info = read(account)
    if isRestricted(info) or type(info) ~= "table" or not isReadableString(info.battleTag) then return end
    return info.battleTag:match("^([^#|%c]+)#")
end

local function isDiscordUser(event, user)
    if event == "CHAT_MSG_GUILD_DISCORD" then return true end
    if isRestricted(user) or type(user) ~= "table" then return false end
    return (readableNumber(user.userID) or 0) ~= 0
end

local function isOwnMessage(event, guid, account)
    if outgoingWhispers[event] then return true end
    if isReadableString(guid) then
        local playerGUID = UnitGUID("player")
        return isReadableString(playerGUID) and guid == playerGUID
    end
    if not BNIsSelf or not isReadableNumber(account) or account == 0 then return false end
    local own = BNIsSelf(account)
    return not isRestricted(own) and own
end

local function rememberTarget(target)
    targets[sequence] = target
    local numbers = targetNumbers[target.channel] or {}
    targetNumbers[target.channel] = numbers
    table.insert(numbers, sequence)
    if #numbers > targetLimit then targets[table.remove(numbers, 1)] = nil end
end

local function afterAddMessage(chatFrame, display, _, _, _, _, _, _, event, args)
    if not isReadableString(event) or not isReadableString(display) or isRestricted(args) then return end
    local channel = channels[event]
    if (not channel and event ~= "CHAT_MSG_CHANNEL") or type(args) ~= "table" then return end
    updateActiveFrame()
    if chatFrame ~= activeFrame then return end
    local body, sender, _, _, _, _, zoneChannelID, channelIndex, channelName, _, lineID, guid, account,
        _, _, _, _, discordUser = SafeUnpack(args)
    if event == "CHAT_MSG_CHANNEL" then
        channel = numberedChannel(zoneChannelID, channelIndex)
        if not channel then return end
    end
    if not isReadableString(body) or not isReadableString(sender) then return end
    local own = isOwnMessage(event, guid, account)
    if own and incomingWhispers[event] then return end
    local target = sender
    local name = sender:find("|K", 1, true) and battleNetName(account) or sender
    sender = name
    if (event == "CHAT_MSG_CHANNEL" or event == "CHAT_MSG_COMMUNITIES_CHANNEL")
        and isReadableString(channelName) then
        sender = sender .. "\000" .. channelName
    end
    body = visibleText(body)
    if body == "" or not newLine(lineID) then return end
    sequence = sequence + 1
    rememberTarget({channel = channel % officialChannel, name = target, check = hexadecimal(checksum(name)),
        index = readableNumber(channelIndex), account = readableNumber(account), event = event,
        discord = isDiscordUser(event, discordUser)})
    local data = encodeRecord(own and channel + ownMessage or channel, sender, body)
    table.insert(messages, {data = data, addedAt = GetTime()})
    messageBytes = messageBytes + #data
    dropOldMessages()
    dirty = true
end

local function hookFrame(chatFrame)
    if chatFrame and not hooked[chatFrame] and type(chatFrame.AddMessage) == "function" then
        hooksecurefunc(chatFrame, "AddMessage", afterAddMessage)
        hooked[chatFrame] = true
    end
end

local function physical(value, unit)
    return math.max(0, math.min(65535, math.floor(value / unit + 0.5)))
end

local function visibleEdges(region)
    if type(region) ~= "table" or type(region.IsVisible) ~= "function" or not region:IsVisible() then return end
    local left, top = region:GetLeft(), region:GetTop()
    local width, height = region:GetWidth(), region:GetHeight()
    local scale, parentScale = region:GetEffectiveScale(), UIParent:GetEffectiveScale()
    for _, value in ipairs({left, top, width, height, scale, parentScale}) do
        if not isReadableNumber(value) then return end
    end
    if width <= 0 or height <= 0 or parentScale <= 0 then return end
    local ratio = scale / parentScale
    return left * ratio, top * ratio, (left + width) * ratio, (top - height) * ratio
end

local function tabButton(owner, index)
    local listed = not isRestricted(owner.Tabs) and type(owner.Tabs) == "table" and owner.Tabs[index]
    if listed then return listed end
    local name = type(owner.GetName) == "function" and owner:GetName()
    if isReadableString(name) then return _G[name .. "Tab" .. index] end
end

local function windowBounds(candidate)
    local left, top, right, bottom = visibleEdges(candidate)
    if not left then return end
    local tabCount = candidate.numTabs
    if isReadableNumber(tabCount) then
        for index = 1, math.min(tabCount, maxTabs) do
            local tabLeft, tabTop, tabRight, tabBottom = visibleEdges(tabButton(candidate, index))
            if tabLeft then
                left, top = math.min(left, tabLeft), math.max(top, tabTop)
                right, bottom = math.max(right, tabRight), math.min(bottom, tabBottom)
            end
        end
    end
    return uint16(physical(left, xUnit)) .. uint16(physical(UIParent:GetHeight() - top, yUnit))
        .. uint16(physical(right - left, xUnit)) .. uint16(physical(top - bottom, yUnit))
end

local function updateGameWindows()
    if not xUnit then return end
    local seen, found = {}, {}
    local function consider(candidate)
        if candidate == nil or seen[candidate] then return end
        seen[candidate] = true
        local bounds = windowBounds(candidate)
        if bounds then table.insert(found, bounds) end
    end
    for _, name in ipairs(UISpecialFrames or {}) do consider(_G[name]) end
    if GetUIPanel then
        for _, slot in ipairs(panelSlots) do consider(GetUIPanel(slot)) end
    end
    for _, name in ipairs(namedWindows) do consider(_G[name]) end
    local section
    if #found > maxGameWindows then
        section = string.char(tooManyWindows)
    else
        section = string.char(#found) .. table.concat(found)
    end
    if section ~= windowSection then
        windowSection = section
        dirty = true
    end
end

local function applySize(value)
    chosenSize = sizes[value] or sizes.medium
    applyShape()
end

local function applyPosition(value)
    local chosen = positions[value] and value or "bottomleft"
    if chosen ~= position then
        position = chosen
        layoutDirty = true
        startEpoch()
    end
end

local labels = {
    ["zh-Hans"] = {
        size = "色块大小", sizeTooltip = "色块越小越不显眼，但更容易漏掉消息。",
        small = "小", medium = "中", large = "大",
        largeNarrow = "大（按「中」显示）",
        largeNarrowReason = "画面较窄，角落里放不下「大」，色块按「中」显示。",
        position = "色块位置", positionTooltip = "色块所在的画面角落。",
        bottomright = "右下角", bottomleft = "左下角",
        openMissing = "AzerLator：找不到这条消息，可能是重载界面前的记录，没有打开聊天框。",
        openUnavailable = "AzerLator：这条消息没有可以打开的聊天框。",
    },
    ["zh-Hant"] = {
        size = "色塊大小", sizeTooltip = "色塊越小越不顯眼，但更容易漏掉訊息。",
        small = "小", medium = "中", large = "大",
        largeNarrow = "大（以「中」顯示）",
        largeNarrowReason = "畫面較窄，角落裡放不下「大」，色塊以「中」顯示。",
        position = "色塊位置", positionTooltip = "色塊所在的畫面角落。",
        bottomright = "右下角", bottomleft = "左下角",
        openMissing = "AzerLator：找不到這則訊息，可能是重新載入介面前的記錄，沒有打開聊天框。",
        openUnavailable = "AzerLator：這則訊息沒有可以打開的聊天框。",
    },
    ja = {
        size = "カラーブロックの大きさ", sizeTooltip = "小さいほど目立ちませんが、メッセージを取りこぼしやすくなります。",
        small = "小", medium = "中", large = "大",
        largeNarrow = "大（「中」で表示）",
        largeNarrowReason = "画面が狭く、隅に「大」が収まらないため、「中」で表示しています。",
        position = "カラーブロックの位置", positionTooltip = "カラーブロックを置く画面の隅です。",
        bottomright = "右下", bottomleft = "左下",
        openMissing = "AzerLator：このメッセージが見つかりません。UI を再読み込みする前の記録の可能性があります。チャット欄は開いていません。",
        openUnavailable = "AzerLator：このメッセージには開けるチャット欄がありません。",
    },
    en = {
        size = "Color block size", sizeTooltip = "Smaller blocks are less noticeable but more likely to miss messages.",
        small = "Small", medium = "Medium", large = "Large",
        largeNarrow = "Large (as Medium)",
        largeNarrowReason = "The screen is too narrow to fit Large in the corner, so the block is shown as Medium.",
        position = "Color block position", positionTooltip = "Screen corner for the color block.",
        bottomright = "Bottom right", bottomleft = "Bottom left",
        openMissing = "AzerLator: This message was not found. It may be from before the UI was reloaded. "
            .. "The chat box was not opened.",
        openUnavailable = "AzerLator: This message has no chat box to open.",
    },
}

local function chosenLabels()
    local language = type(private) == "table" and private.language
    if type(language) == "string" and labels[language] then return labels[language] end
    local locale = GetLocale and GetLocale()
    return locale == "zhCN" and labels["zh-Hans"] or locale == "zhTW" and labels["zh-Hant"] or labels.en
end

local function loadSettings()
    if type(AzerLatorSettings) ~= "table" then AzerLatorSettings = {} end
    if not sizes[AzerLatorSettings.size] then AzerLatorSettings.size = "medium" end
    if not positions[AzerLatorSettings.position] then AzerLatorSettings.position = "bottomleft" end
    applySize(AzerLatorSettings.size)
    applyPosition(AzerLatorSettings.position)
end

local function registerSettings()
    if not (Settings and Settings.RegisterVerticalLayoutCategory and Settings.RegisterAddOnSetting) then return end
    local text = chosenLabels()
    local category = Settings.RegisterVerticalLayoutCategory("AzerLator")
    local function dropdown(key, default, choices, tooltip, apply)
        local setting = Settings.RegisterAddOnSetting(category, "AzerLator_" .. key, key, AzerLatorSettings,
            Settings.VarType.String, text[key], default)
        setting:SetValueChangedCallback(function(_, value) apply(value) end)
        local function options()
            local container = Settings.CreateControlTextContainer()
            for _, choice in ipairs(choices) do
                local unavailable = key == "size" and narrow and not sizes[choice].narrowColumns
                local option = container:Add(choice, unavailable and text.largeNarrow or text[choice])
                if unavailable and type(option) == "table" then option.disabled = text.largeNarrowReason end
            end
            return container:GetData()
        end
        Settings.CreateDropdown(category, setting, options, tooltip)
    end
    dropdown("size", "medium", {"small", "medium", "large"}, text.sizeTooltip, applySize)
    dropdown("position", "bottomleft", {"bottomright", "bottomleft"}, text.positionTooltip, applyPosition)
    Settings.RegisterAddOnCategory(category)
    categoryID = category:GetID()
end

local channelTypes = {[3] = "/PARTY", [4] = "/RAID", [5] = "/INSTANCE_CHAT", [9] = "/GUILD", [10] = "/OFFICER"}
local numberedChannels = {[7] = true, [8] = true, [12] = true, [15] = true}
local battleNetWhisper, community = 14, 15

local function say(line)
    DEFAULT_CHAT_FRAME:AddMessage(line)
end

local function chatFunction(name)
    return ChatFrameUtil and ChatFrameUtil[name] or _G["ChatFrame_" .. name]
end

local function openName(target)
    local account = target.account ~= 0 and target.account
    if target.discord then
        say(chosenLabels().openUnavailable)
    elseif target.channel ~= battleNetWhisper and not (target.channel == community and account) then
        chatFunction("SendTell")(target.name)
    elseif not account or BNIsFriend(account) then
        chatFunction("SendBNetTell")(target.name)
    else
        chatFunction("SendBNetTell")(BNGetDisplayName(account))
    end
end

local function openChannel(target)
    if target.event == "CHAT_MSG_GUILD_DISCORD" then
        chatFunction("OpenChat")("/GUILD_DISCORD")
    elseif channelTypes[target.channel] then
        chatFunction("OpenChat")(channelTypes[target.channel])
    elseif not numberedChannels[target.channel] or not target.index then
        say(chosenLabels().openUnavailable)
    elseif GetChannelName(target.index) ~= 0 then
        chatFunction("OpenChat")("/" .. target.index)
    end
end

local openers = {name = openName, channel = openChannel}

local function openTarget(from, number, check, kind)
    local target = from == sessionHex and targets[number]
    if not target or target.check ~= check or not openers[kind] then
        say(chosenLabels().openMissing)
        return
    end
    C_Timer.After(0, function() openers[kind](target) end)
end

SLASH_AZERLATOR1 = "/azerlator"
SlashCmdList.AZERLATOR = function(message)
    local from, number, check, kind = message:match("^" .. openPattern)
    if from then return openTarget(from, tonumber(number), check, kind) end
    if categoryID then Settings.OpenToCategory(categoryID) end
end

local elapsedSincePaint, elapsedSinceWindows = 0, 0
frame:RegisterEvent("ADDON_LOADED")
frame:RegisterEvent("PLAYER_LOGIN")
frame:SetScript("OnEvent", function(_, event, name)
    if event == "ADDON_LOADED" then
        if name == "AzerLator" then
            loadSettings()
            registerSettings()
        end
        return
    end
    if not (FCFDock_GetSelectedWindow and SafeUnpack and C_ChatInfo and C_ChatInfo.IsChatLineCensored) then return end
    session = uint32(GetServerTime()) .. uint32(math.random(0, 2147483646))
    sessionHex = hexadecimal(session)
    for _, chatFrameName in ipairs(CHAT_FRAMES or {}) do hookFrame(_G[chatFrameName]) end
    frame:SetScript("OnUpdate", function(_, elapsed)
        elapsedSincePaint = elapsedSincePaint + elapsed
        elapsedSinceWindows = elapsedSinceWindows + elapsed
        updateActiveFrame()
        hookFrame(activeFrame)
        if elapsedSinceWindows >= 0.2 then
            elapsedSinceWindows = 0
            updateGameWindows()
        end
        if elapsedSincePaint >= 0.02 then
            elapsedSincePaint = 0
            paint()
        end
    end)
end)
