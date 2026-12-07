SECRET = {}
printedLines = {}
UIParent = {}
GENERAL_CHAT_DOCK = {}
CHAT_FRAMES = {"ChatFrame1", "ChatFrame2"}

local function chatFrame(id)
    return {
        GetID = function() return id end,
        IsVisible = function() return true end,
        AddMessage = function(_, text) table.insert(printedLines, text) end,
    }
end

ChatFrame1 = chatFrame(1)
ChatFrame2 = chatFrame(2)
activeTab = ChatFrame1
DEFAULT_CHAT_FRAME = ChatFrame1

timers, tellCalls, bnetTellCalls, openChatCalls = {}, {}, {}, {}
friendAccounts, selfAccounts, joinedChannels = {}, {}, {}
C_Timer = {After = function(_, callback) table.insert(timers, callback) end}
ChatFrameUtil = {
    SendTell = function(name) table.insert(tellCalls, name) end,
    SendBNetTell = function(name) table.insert(bnetTellCalls, name) end,
    OpenChat = function(text) table.insert(openChatCalls, text) end,
}
function runTimers()
    local due = timers
    timers = {}
    for _, callback in ipairs(due) do callback() end
end
function BNIsFriend(account) return friendAccounts[account] == true end
function BNIsSelf(account) return selfAccounts[account] == true end
battleTags = {}
C_BattleNet = {GetAccountInfoByID = function(account)
    return battleTags[account] and {accountName = "|Kq" .. account .. "|k", battleTag = battleTags[account]}
end}
function BNGetDisplayName(account) return "Display-" .. account end
function GetChannelName(index) return joinedChannels[index] or 0 end

local eventHandler
local updater
local events = {}
tiles = {}
textures = {}
frames = {}
now = 100

local function region()
    local item = {points = {}}
    function item:SetPoint(point, relativeTo, relativePoint, x, y)
        table.insert(self.points, {point = point, relativeTo = relativeTo, relativePoint = relativePoint,
            x = x or 0, y = y or 0})
    end
    function item:ClearAllPoints() self.points = {} end
    function item:SetAllPoints(target) self.points = {{point = "ALL", relativeTo = target}} end
    function item:SetSize(width, height) self.width, self.height = width, height end
    function item:Show() self.visible = true end
    function item:Hide() self.visible = false end
    return item
end

function CreateFrame(_, _, parent)
    local frame = region()
    frame.parent = parent
    frame.visible = true
    function frame:RegisterEvent(name) events[name] = true end
    function frame:SetFrameStrata(strata) self.strata = strata end
    function frame:SetFrameLevel(level) self.level = level end
    function frame:SetScript(name, callback)
        if name == "OnUpdate" then updater = callback else eventHandler = callback end
    end
    function frame:CreateTexture(_, layer, _, sublevel)
        local texture = region()
        texture.layer, texture.sublevel, texture.parent = layer, sublevel or 0, self
        function texture:SetColorTexture(red, green, blue)
            self.rgb = {red, green, blue}
            self.color = red * 4 + green * 2 + blue
        end
        if layer == "OVERLAY" then table.insert(tiles, texture) else table.insert(textures, texture) end
        return texture
    end
    table.insert(frames, frame)
    return frame
end

screenWidth, screenHeight, uiWidth, uiHeight = 5120, 1440, 2560, 720
function GetPhysicalScreenSize() return screenWidth, screenHeight end
function UIParent:GetWidth() return uiWidth end
function UIParent:GetHeight() return uiHeight end
function UIParent:GetEffectiveScale() return 1 end
function GetServerTime() return 1700000000 end
function GetTime() return now end
function FCFDock_GetSelectedWindow() return activeTab end
function issecretvalue(value) return value == SECRET end
function SafeUnpack(values) return unpack(values, 1, 18) end
function UnitGUID(unit) if unit == "player" then return "Player-1-0001" end end
C_ChatInfo = {
    IsChatLineCensored = function(id) return id == 13 end,
    GetGeneralChannelLocalID = function() return generalChannelIndex end,
}
generalChannelIndex = 5

C_AddOns = {
    GetAddOnMetadata = function(name, field)
        if name == "AzerLator" and field == "Version" then return addonVersion end
    end,
}

locale = "zhCN"
function GetLocale() return locale end
SlashCmdList = {}
registeredSettings = {}
Settings = {VarType = {String = "string"}}
function Settings.RegisterVerticalLayoutCategory(name)
    settingsCategory = {name = name}
    function settingsCategory:GetID() return 4242 end
    return settingsCategory
end
function Settings.RegisterAddOnCategory(category) registeredCategory = category end
function Settings.RegisterAddOnSetting(category, variable, key, variables, kind, name, default)
    local setting = {category = category, variable = variable, key = key, variables = variables, kind = kind,
        name = name, default = default}
    function setting:SetValueChangedCallback(callback) self.callback = callback end
    function setting:GetValue() return self.variables[self.key] end
    function setting:SetValue(value)
        self.variables[self.key] = value
        if self.callback then self.callback(self, value) end
    end
    registeredSettings[key] = setting
    return setting
end
function Settings.CreateControlTextContainer()
    local container = {data = {}}
    function container:Add(value, label)
        local option = {value = value, label = label, text = label}
        table.insert(self.data, option)
        return option
    end
    function container:GetData() return self.data end
    return container
end
function Settings.CreateDropdown(category, setting, options, tooltip)
    setting.options, setting.tooltip = options, tooltip
end
function Settings.OpenToCategory(id) openedCategory = id end

function editBox(name, text)
    local box = {text = text or ""}
    function box:GetText() return self.text end
    function box:GetName() return name end
    _G[name] = box
    return box
end

chatEditBox = editBox("ChatFrame1EditBox")
otherEditBox = editBox("AuctionHouseSearchBox")
keyboardFocus = nil
function GetCurrentKeyBoardFocus() return keyboardFocus end
function ChatEdit_GetActiveWindow() return chatEditBox end

uiPanels = {}
function GetUIPanel(key) return uiPanels[key] end
UISpecialFrames = {"CharacterFrame", "BankFrame"}

function gameWindow(name, left, top, width, height, scale)
    local frame = {shown = false, left = left, top = top, width = width, height = height, scale = scale or 1}
    function frame:IsShown() return self.shown end
    function frame:IsVisible() return self.shown end
    function frame:GetLeft() return self.left end
    function frame:GetTop() return self.top end
    function frame:GetWidth() return self.width end
    function frame:GetHeight() return self.height end
    function frame:GetEffectiveScale() return self.scale end
    function frame:GetName() return name end
    _G[name] = frame
    return frame
end

gameWindow("MerchantFrame", 20, 700, 336, 440)
gameWindow("CharacterFrame", 20, 700, 338, 424)
gameWindow("BankFrame", 400, 650, 386, 400)
gameWindow("WorldMapFrame", 100, 650, 1000, 600)
gameWindow("GameMenuFrame", 540, 500, 200, 300)
gameWindow("SettingsPanel", 200, 650, 880, 600)
gameWindow("ContainerFrameCombinedBags", 900, 400, 300, 300)
for index = 1, 13 do gameWindow("ContainerFrame" .. index, 1000, 400 - index, 200, 300, 0.8) end
for index = 1, 4 do gameWindow("StaticPopup" .. index, 450, 600 - index * 10, 380, 120) end
gameWindow("GameTooltip", 1000, 200, 250, 100)
gameWindow("MainMenuBar", 400, 60, 500, 60)
gameWindow("AuctionHouseFrame", 100, 600, 800, 538)
gameWindow("CharacterFrameTab1", 31, 278, 80, 32)
gameWindow("CharacterFrameTab2", 114, 278, 80, 32)
gameWindow("CharacterFrameTab3", 197, 100, 80, 32)

function hooksecurefunc(target, name, callback)
    local original = target[name]
    target[name] = function(self, ...)
        original(self, ...)
        callback(self, ...)
    end
end

function load()
    eventHandler(nil, "ADDON_LOADED", "SomethingElse")
    eventHandler(nil, "ADDON_LOADED", "AzerLator")
end

function login()
    load()
    eventHandler(nil, "PLAYER_LOGIN")
    tick()
end

function tick() updater(nil, 0.025) end

function advance(seconds)
    now = now + seconds
    updater(nil, seconds)
end

function addChat(tab, event, body, sender, id, zoneChannelID, channelIndex, channelBaseName, guid, account, discordUser)
    _G["ChatFrame" .. tab]:AddMessage("Rendered", 1, 1, 1, 1, 1, 1, event,
        {body, sender, nil, nil, nil, nil, zoneChannelID, channelIndex, channelBaseName, nil, id, guid, account, nil, nil, nil, nil,
            discordUser and {userID = discordUser}})
end

function visibleDigits()
    local digits = {}
    for index = 1, #tiles do
        if not tiles[index].visible then break end
        table.insert(digits, tiles[index].color)
    end
    return digits
end

function eventRegistered(name) return events[name] == true end
