from django import forms

from .colors import DEFAULT_GREEN, DEFAULT_RED, normalize_hex
from .formations import (
    DEFAULT_COUNTS,
    DEFAULT_FORMATIONS,
    PLAYER_COUNTS,
    formation_label,
    formations_for_count,
    is_valid_formation,
)
from .models import Player
from .services import normalize_player_name

COUNT_CHOICES = [(count, f"{count} 人制") for count in PLAYER_COUNTS]
FORMATION_CHOICES = [
    (
        f"{count} 人制",
        [
            (name, formation_label(name))
            for name in formations_for_count(count, include_free=True)
        ],
    )
    for count in PLAYER_COUNTS
]


class PlayerForm(forms.ModelForm):
    class Meta:
        model = Player
        fields = ["name", "number", "goals", "assists", "appearances", "note"]
        labels = {
            "name": "姓名",
            "number": "球衣号码",
            "goals": "赛季进球",
            "assists": "赛季助攻",
            "appearances": "赛季出场",
            "note": "备注",
        }
        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "text-input",
                    "placeholder": "例如：张伟",
                    "autocomplete": "off",
                }
            ),
            "number": forms.NumberInput(
                attrs={"class": "text-input", "min": 1, "max": 99, "placeholder": "1–99"}
            ),
            "goals": forms.NumberInput(
                attrs={"class": "text-input", "min": 0, "placeholder": "0"}
            ),
            "assists": forms.NumberInput(
                attrs={"class": "text-input", "min": 0, "placeholder": "0"}
            ),
            "appearances": forms.NumberInput(
                attrs={"class": "text-input", "min": 0, "placeholder": "0"}
            ),
            "note": forms.TextInput(
                attrs={
                    "class": "text-input",
                    "placeholder": "例如：绿衣 10 号 / 门将 1 号",
                    "autocomplete": "off",
                    "maxlength": 100,
                }
            ),
        }
        help_texts = {
            "name": "姓名在队内唯一，Excel 批量导入时按姓名匹配同一位球员。",
            "number": "号码范围 1–99，队内允许重号，可用备注记录其他号码。",
            "goals": "当前赛季累计进球数，可随时在球员库中快速加减。",
            "assists": "当前赛季累计助攻数，可随时在球员库中快速加减。",
            "appearances": "当前赛季累计出场次数，可随时在球员库中快速加减。",
            "note": "选填。可记录其他号码、场上位置等补充信息。",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["goals"].required = False
        self.fields["assists"].required = False
        self.fields["appearances"].required = False
        self.fields["note"].required = False
        self.fields["name"].error_messages["unique"] = (
            "球员库中已经有一名同名球员了，请加上区分称呼。"
        )
        self.fields["number"].error_messages["invalid"] = "请输入 1–99 之间的整数号码。"
        self.fields["number"].error_messages["min_value"] = "球衣号码最小为 1。"
        self.fields["number"].error_messages["max_value"] = "球衣号码最大为 99。"

    def clean_name(self):
        name = normalize_player_name(self.cleaned_data.get("name"))
        if not name:
            raise forms.ValidationError("请填写球员姓名。")
        return name

    def clean_goals(self):
        value = self.cleaned_data.get("goals")
        return 0 if value is None else value

    def clean_assists(self):
        value = self.cleaned_data.get("assists")
        return 0 if value is None else value

    def clean_appearances(self):
        value = self.cleaned_data.get("appearances")
        return 0 if value is None else value

    def clean_note(self):
        return (self.cleaned_data.get("note") or "").strip()


class MatchSetupForm(forms.Form):
    title = forms.CharField(
        label="比赛名称",
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "text-input",
                "placeholder": "例如：周末队内对抗赛",
                "autocomplete": "off",
            }
        ),
    )
    date = forms.DateField(
        label="比赛日期",
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"class": "text-input", "type": "date"}
        ),
    )
    match_time = forms.TimeField(
        label="比赛时间",
        required=False,
        input_formats=["%H:%M"],
        widget=forms.TimeInput(
            format="%H:%M",
            attrs={
                "class": "text-input",
                "type": "text",
                "placeholder": "HH:MM，例如 19:30",
                "inputmode": "numeric",
                "autocomplete": "off",
            },
        ),
        help_text="选填，24 小时制，格式 HH:MM（例如 19:30）；也可在排阵看板标题行直接选择。",
    )
    participants = forms.ModelMultipleChoiceField(
        queryset=Player.objects.none(),
        label="参赛球员",
        widget=forms.CheckboxSelectMultiple,
        error_messages={"required": "请至少勾选一名参赛球员。"},
    )
    red_count = forms.TypedChoiceField(
        label="人数",
        choices=COUNT_CHOICES,
        coerce=int,
        initial=DEFAULT_COUNTS["red"],
        widget=forms.Select(attrs={"class": "select-input"}),
        error_messages={"invalid_choice": "人数只能选择 9–13 人制。"},
    )
    red_formation = forms.ChoiceField(
        label="阵型",
        choices=FORMATION_CHOICES,
        initial=DEFAULT_FORMATIONS["red"],
        widget=forms.Select(attrs={"class": "select-input"}),
    )
    green_count = forms.TypedChoiceField(
        label="人数",
        choices=COUNT_CHOICES,
        coerce=int,
        initial=DEFAULT_COUNTS["green"],
        widget=forms.Select(attrs={"class": "select-input"}),
        error_messages={"invalid_choice": "人数只能选择 9–13 人制。"},
    )
    green_formation = forms.ChoiceField(
        label="阵型",
        choices=FORMATION_CHOICES,
        initial=DEFAULT_FORMATIONS["green"],
        widget=forms.Select(attrs={"class": "select-input"}),
    )
    red_color = forms.CharField(
        label="队服颜色",
        initial=DEFAULT_RED,
        widget=forms.TextInput(attrs={"class": "color-input", "type": "color"}),
    )
    green_color = forms.CharField(
        label="队服颜色",
        initial=DEFAULT_GREEN,
        widget=forms.TextInput(attrs={"class": "color-input", "type": "color"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["participants"].queryset = Player.objects.all()
        self.fields["participants"].error_messages["invalid_choice"] = (
            "选择的球员不存在或已被删除，请刷新页面后重试。"
        )

    def clean_title(self):
        title = self.cleaned_data.get("title", "").strip()
        if not title:
            raise forms.ValidationError("请填写比赛名称。")
        return title

    def clean_red_formation(self):
        formation = self.cleaned_data.get("red_formation")
        count = self.cleaned_data.get("red_count")
        if count is not None and not is_valid_formation(count, formation):
            raise forms.ValidationError("所选阵型不属于当前人数，请重新选择。")
        return formation

    def clean_green_formation(self):
        formation = self.cleaned_data.get("green_formation")
        count = self.cleaned_data.get("green_count")
        if count is not None and not is_valid_formation(count, formation):
            raise forms.ValidationError("所选阵型不属于当前人数，请重新选择。")
        return formation

    def clean_red_color(self):
        color = normalize_hex(self.cleaned_data.get("red_color"))
        if color is None:
            raise forms.ValidationError("请输入合法的颜色值（例如 #e53935）。")
        return color

    def clean_green_color(self):
        color = normalize_hex(self.cleaned_data.get("green_color"))
        if color is None:
            raise forms.ValidationError("请输入合法的颜色值（例如 #2e7d32）。")
        return color

    def clean(self):
        cleaned = super().clean()
        red_count = cleaned.get("red_count")
        green_count = cleaned.get("green_count")
        participants = cleaned.get("participants")
        red_color = cleaned.get("red_color")
        green_color = cleaned.get("green_color")

        if participants is not None and red_count and green_count:
            required = red_count + green_count
            selected = len(participants)
            if selected < required:
                self.add_error(
                    "participants",
                    f"两队共需要 {required} 名首发（红队 {red_count} 人 + 绿队 {green_count} 人），"
                    f"当前只勾选了 {selected} 人，还差 {required - selected} 人。",
                )

        if red_color and green_color and red_color == green_color:
            self.add_error("green_color", "两队队服颜色不能相同，请更换其中一队的颜色。")

        return cleaned


class DeepSeekSettingsForm(forms.Form):
    api_key = forms.CharField(
        label="DeepSeek API Key",
        required=False,
        max_length=255,
        widget=forms.PasswordInput(
            render_value=False,
            attrs={
                "class": "text-input",
                "placeholder": "sk-...",
                "autocomplete": "off",
                "autocapitalize": "off",
                "spellcheck": "false",
            },
        ),
        help_text="输入新的 Key 并保存；留空则保持当前 Key 不变。",
    )
    clear_key = forms.BooleanField(label="清除已保存的 API Key", required=False)

    def clean_api_key(self):
        value = (self.cleaned_data.get("api_key") or "").strip()
        if not value:
            return ""
        if any(character.isspace() for character in value):
            raise forms.ValidationError("API Key 不能包含空格、换行等空白字符。")
        return value

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("clear_key") and cleaned.get("api_key"):
            self.add_error(
                "clear_key",
                "如需清除已保存的 Key，请不要同时填写新的 API Key。",
            )
        return cleaned
