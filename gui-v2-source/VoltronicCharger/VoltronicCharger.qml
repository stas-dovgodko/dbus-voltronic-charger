import QtQuick
import Victron.VenusOS

DeviceListPluginPage {
    id: root

    title: "Voltronic inverter"

    function currentOptions(csv) {
        if (!csv) {
            return []
        }
        var values = String(csv).split(",")
        var result = []
        for (var i = 0; i < values.length; ++i) {
            var value = Number(values[i])
            result.push({ display: value + " A", value: value })
        }
        return result
    }

    GradientListView {
        model: VisibleItemModel {
            ListText {
                text: "Connection"
                dataItem.uid: root.device.serviceUid + "/Connected"
                secondaryText: dataItem.value === 1 ? "Connected" : "Disconnected"
            }
            ListText {
                text: "Operating mode"
                dataItem.uid: root.device.serviceUid + "/Mode"
                secondaryText: dataItem.value === 4 ? "Solar charging only" : "Charging enabled"
            }
            ListText {
                text: "Battery"
                dataItem.uid: root.device.serviceUid + "/Dc/0/Voltage"
            }
            ListText {
                text: "Battery charge current"
                dataItem.uid: root.device.serviceUid + "/Protocol/ReportedBatteryChargingCurrent"
            }
            ListText {
                text: "PV charging power"
                dataItem.uid: root.device.serviceUid + "/Pv/0/P"
            }
            ListText {
                text: "AC output power"
                dataItem.uid: root.device.serviceUid + "/Ac/Out/L1/P"
            }
            ListNavigation {
                text: "Live data"
                onClicked: Global.pageManager.pushPage(liveDataPage, {
                    serviceUid: root.device.serviceUid
                })
            }
            ListNavigation {
                text: "Charging settings"
                onClicked: Global.pageManager.pushPage(chargingSettingsPage, {
                    serviceUid: root.device.serviceUid
                })
            }
            ListNavigation {
                text: "Inverter settings"
                onClicked: Global.pageManager.pushPage(inverterSettingsPage, {
                    serviceUid: root.device.serviceUid
                })
            }
            ListNavigation {
                text: "Behavior and alarms"
                onClicked: Global.pageManager.pushPage(flagSettingsPage, {
                    serviceUid: root.device.serviceUid
                })
            }
            ListNavigation {
                text: "Ratings and diagnostics"
                onClicked: Global.pageManager.pushPage(diagnosticsPage, {
                    serviceUid: root.device.serviceUid
                })
            }
        }
    }

    Component {
        id: liveDataPage

        Page {
            id: livePage
            required property string serviceUid
            title: "Voltronic live data"

            GradientListView {
                model: VisibleItemModel {
                    ListText { text: "Battery voltage"; dataItem.uid: livePage.serviceUid + "/Dc/0/Voltage" }
                    ListText { text: "Battery state of charge"; dataItem.uid: livePage.serviceUid + "/Soc" }
                    ListText { text: "Battery charge current"; dataItem.uid: livePage.serviceUid + "/Protocol/ReportedBatteryChargingCurrent" }
                    ListText { text: "Battery discharge current"; dataItem.uid: livePage.serviceUid + "/Protocol/BatteryDischargeCurrent" }
                    ListText { text: "Heatsink temperature"; dataItem.uid: livePage.serviceUid + "/Temperature" }
                    ListText { text: "PV voltage"; dataItem.uid: livePage.serviceUid + "/Pv/0/V" }
                    ListText { text: "PV current for battery"; dataItem.uid: livePage.serviceUid + "/Pv/0/I" }
                    ListText { text: "PV charging power"; dataItem.uid: livePage.serviceUid + "/Pv/0/P" }
                    ListText { text: "SCC battery voltage"; dataItem.uid: livePage.serviceUid + "/Protocol/SccBatteryVoltage" }
                    ListText { text: "Grid voltage"; dataItem.uid: livePage.serviceUid + "/Ac/In/L1/V" }
                    ListText { text: "Grid frequency"; dataItem.uid: livePage.serviceUid + "/Ac/In/L1/F" }
                    ListText { text: "Estimated AC input current"; dataItem.uid: livePage.serviceUid + "/Ac/In/L1/I" }
                    ListText { text: "Estimated AC input power"; dataItem.uid: livePage.serviceUid + "/Ac/In/L1/P" }
                    ListText { text: "Output voltage"; dataItem.uid: livePage.serviceUid + "/Ac/Out/L1/V" }
                    ListText { text: "Output frequency"; dataItem.uid: livePage.serviceUid + "/Ac/Out/L1/F" }
                    ListText { text: "Output active power"; dataItem.uid: livePage.serviceUid + "/Ac/Out/L1/P" }
                    ListText { text: "Output apparent power"; dataItem.uid: livePage.serviceUid + "/Ac/Out/L1/S" }
                    ListText { text: "Output load"; dataItem.uid: livePage.serviceUid + "/Ac/Out/L1/LoadPercentage" }
                    ListText { text: "DC bus voltage"; dataItem.uid: livePage.serviceUid + "/Protocol/BusVoltage" }
                    ListText { text: "AC charging"; dataItem.uid: livePage.serviceUid + "/Protocol/AcCharging"; secondaryText: dataItem.value === 1 ? "Active" : "Inactive" }
                    ListText { text: "Solar charging"; dataItem.uid: livePage.serviceUid + "/Protocol/SccCharging"; secondaryText: dataItem.value === 1 ? "Active" : "Inactive" }
                }
            }
        }
    }

    Component {
        id: chargingSettingsPage

        Page {
            id: chargePage
            required property string serviceUid
            title: "Voltronic charging settings"

            VeQuickItem { id: chargeConnected; uid: chargePage.serviceUid + "/Connected" }
            VeQuickItem { id: currentWrites; uid: chargePage.serviceUid + "/Protocol/CurrentLimitWritesEnabled" }
            VeQuickItem { id: modeWrites; uid: chargePage.serviceUid + "/Protocol/ModeWritesEnabled" }
            VeQuickItem { id: settingWrites; uid: chargePage.serviceUid + "/Protocol/SettingsWritesEnabled" }
            VeQuickItem { id: totalChoices; uid: chargePage.serviceUid + "/Capabilities/ChargeCurrentLimits" }
            VeQuickItem { id: utilityChoices; uid: chargePage.serviceUid + "/Capabilities/UtilityChargeCurrentLimits" }

            GradientListView {
                model: VisibleItemModel {
                    ListText {
                        text: "Write access"
                        secondaryText: chargeConnected.value !== 1
                            ? "Inverter disconnected"
                            : (currentWrites.value === 1 || modeWrites.value === 1 || settingWrites.value === 1)
                                ? "Enabled by config.ini"
                                : "Read only; enable writes in config.ini"
                    }
                    ListRadioButtonGroup {
                        text: "Charger mode"
                        dataItem.uid: chargePage.serviceUid + "/Mode"
                        interactive: chargeConnected.value === 1 && modeWrites.value === 1
                        optionModel: [
                            { display: "On", value: 1 },
                            { display: "Solar only (off)", value: 4 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Charger source priority"
                        dataItem.uid: chargePage.serviceUid + "/Settings/ChargerSourcePriority"
                        interactive: chargeConnected.value === 1 && settingWrites.value === 1
                        optionModel: [
                            { display: "Utility first", value: 0 },
                            { display: "Solar first", value: 1 },
                            { display: "Solar and utility", value: 2 },
                            { display: "Solar only", value: 3 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Maximum total charge current"
                        dataItem.uid: chargePage.serviceUid + "/Settings/ChargeCurrentLimit"
                        interactive: chargeConnected.value === 1 && currentWrites.value === 1
                        optionModel: root.currentOptions(totalChoices.value)
                    }
                    ListRadioButtonGroup {
                        text: "Maximum utility charge current"
                        dataItem.uid: chargePage.serviceUid + "/Settings/UtilityChargeCurrentLimit"
                        interactive: chargeConnected.value === 1 && currentWrites.value === 1
                        optionModel: root.currentOptions(utilityChoices.value)
                    }
                    ListSpinBox {
                        text: "AC input current limit"
                        dataItem.uid: chargePage.serviceUid + "/Ac/In/CurrentLimit"
                        interactive: chargeConnected.value === 1 && currentWrites.value === 1
                        suffix: " A"
                        decimals: 1
                        from: 0.1
                        to: 50
                        stepSize: 0.1
                    }
                }
            }
        }
    }

    Component {
        id: inverterSettingsPage

        Page {
            id: settingsPage
            required property string serviceUid
            title: "Voltronic inverter settings"

            VeQuickItem { id: settingsConnected; uid: settingsPage.serviceUid + "/Connected" }
            VeQuickItem { id: settingsWrites; uid: settingsPage.serviceUid + "/Protocol/SettingsWritesEnabled" }
            VeQuickItem { id: batteryRating; uid: settingsPage.serviceUid + "/Ratings/BatteryVoltage" }
            readonly property bool canWrite: settingsConnected.value === 1 && settingsWrites.value === 1
            readonly property real batteryMinimum: batteryRating.valid ? Number(batteryRating.value) * 0.8 : 0
            readonly property real batteryMaximum: batteryRating.valid ? Number(batteryRating.value) * 1.25 : 99.9

            GradientListView {
                model: VisibleItemModel {
                    ListText {
                        text: "Write access"
                        secondaryText: settingsPage.canWrite
                            ? "Enabled; every change is read back"
                            : "Read only; set allow_setting_writes=true"
                    }
                    ListRadioButtonGroup {
                        text: "Output frequency"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/OutputFrequency"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "50 Hz", value: 50 },
                            { display: "60 Hz", value: 60 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Input voltage range"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/InputVoltageRange"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Appliance", value: 0 },
                            { display: "UPS", value: 1 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Output source priority"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/OutputSourcePriority"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Utility first", value: 0 },
                            { display: "Solar first", value: 1 },
                            { display: "SBU", value: 2 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Battery type"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryType"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "AGM", value: 0 },
                            { display: "Flooded", value: 1 },
                            { display: "User defined", value: 2 },
                            { display: "Pylontech", value: 3 },
                            { display: "Shinheung", value: 4 },
                            { display: "WECO", value: 5 },
                            { display: "Soltaro", value: 6 },
                            { display: "Reserved", value: 7 },
                            { display: "LIB protocol", value: 8 },
                            { display: "Third-party lithium", value: 9 }
                        ]
                    }
                    ListSpinBox {
                        text: "Battery recharge voltage"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryRechargeVoltage"
                        interactive: settingsPage.canWrite
                        suffix: " V"; decimals: 1; stepSize: 0.1
                        from: settingsPage.batteryMinimum; to: settingsPage.batteryMaximum
                    }
                    ListSpinBox {
                        text: "Battery cut-off voltage"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryCutoffVoltage"
                        interactive: settingsPage.canWrite
                        suffix: " V"; decimals: 1; stepSize: 0.1
                        from: settingsPage.batteryMinimum; to: batteryRating.valid ? Number(batteryRating.value) : 99.9
                    }
                    ListSpinBox {
                        text: "Bulk charging voltage"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryBulkVoltage"
                        interactive: settingsPage.canWrite
                        suffix: " V"; decimals: 1; stepSize: 0.1
                        from: batteryRating.valid ? Number(batteryRating.value) : 0; to: settingsPage.batteryMaximum
                    }
                    ListSpinBox {
                        text: "Float charging voltage"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryFloatVoltage"
                        interactive: settingsPage.canWrite
                        suffix: " V"; decimals: 1; stepSize: 0.1
                        from: batteryRating.valid ? Number(batteryRating.value) : 0; to: settingsPage.batteryMaximum
                    }
                    ListSpinBox {
                        text: "Battery redischarge voltage"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/BatteryRedischargeVoltage"
                        interactive: settingsPage.canWrite
                        suffix: " V"; decimals: 1; stepSize: 0.1
                        from: 0; to: settingsPage.batteryMaximum
                    }
                    ListRadioButtonGroup {
                        text: "PV OK condition"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/PvOkCondition"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Any parallel unit has PV", value: 0 },
                            { display: "All parallel units have PV", value: 1 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "PV power balance"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/PvPowerBalance"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Limit PV to charge current", value: 0 },
                            { display: "Include load power", value: 1 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Operation logic"
                        dataItem.uid: settingsPage.serviceUid + "/Settings/OperationLogic"
                        preferredVisible: dataItem.valid
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Automatic", value: 0 },
                            { display: "Online", value: 1 },
                            { display: "ECO", value: 2 }
                        ]
                    }
                    ListRadioButtonGroup {
                        text: "Output mode"
                        caption: "Parallel and phase modes change the electrical topology."
                        dataItem.uid: settingsPage.serviceUid + "/Settings/OutputMode"
                        interactive: settingsPage.canWrite
                        optionModel: [
                            { display: "Single", value: 0 },
                            { display: "Parallel", value: 1 },
                            { display: "Phase 1 of 3", value: 2 },
                            { display: "Phase 2 of 3", value: 3 },
                            { display: "Phase 3 of 3", value: 4 }
                        ]
                    }
                }
            }
        }
    }

    Component {
        id: flagSettingsPage

        Page {
            id: flagsPage
            required property string serviceUid
            title: "Voltronic behavior and alarms"

            VeQuickItem { id: flagsConnected; uid: flagsPage.serviceUid + "/Connected" }
            VeQuickItem { id: flagWrites; uid: flagsPage.serviceUid + "/Protocol/SettingsWritesEnabled" }
            VeQuickItem { id: flagsAvailable; uid: flagsPage.serviceUid + "/Protocol/FlagSettingsAvailable" }
            readonly property bool canWrite: flagsConnected.value === 1
                && flagWrites.value === 1 && flagsAvailable.value === 1
            readonly property var enabledOptions: [
                { display: "Disabled", value: 0 },
                { display: "Enabled", value: 1 }
            ]

            GradientListView {
                model: VisibleItemModel {
                    ListText {
                        text: "Write access"
                        secondaryText: flagsAvailable.value !== 1
                            ? "QFLAG is not supported by this inverter"
                            : flagsPage.canWrite
                                ? "Enabled; every change is read back"
                                : "Read only; set allow_setting_writes=true"
                    }
                    ListRadioButtonGroup {
                        text: "Buzzer"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/BuzzerEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Buzzer in standby"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/StandbyBuzzerEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Overload bypass"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/OverloadBypassEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Wide AC input range"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/WideAcInputEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Power saving"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/PowerSavingEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "LCD return to default page"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/LcdResetEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Restart after overload"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/OverloadRestartEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Restart after over-temperature"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/OverTemperatureRestartEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "LCD backlight"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/BacklightEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Alarm on primary source interruption"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/PrimarySourceInterruptAlarmEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                    ListRadioButtonGroup {
                        text: "Fault code recording"
                        dataItem.uid: flagsPage.serviceUid + "/Settings/FaultCodeRecordEnabled"
                        preferredVisible: dataItem.valid
                        interactive: flagsPage.canWrite && dataItem.valid
                        optionModel: flagsPage.enabledOptions
                    }
                }
            }
        }
    }

    Component {
        id: diagnosticsPage

        Page {
            id: diagPage
            required property string serviceUid
            title: "Voltronic ratings and diagnostics"

            GradientListView {
                model: VisibleItemModel {
                    ListText { text: "Product"; dataItem.uid: diagPage.serviceUid + "/ProductName" }
                    ListText { text: "Inverter model"; dataItem.uid: diagPage.serviceUid + "/Protocol/Model" }
                    ListText { text: "Serial number"; dataItem.uid: diagPage.serviceUid + "/Serial" }
                    ListText { text: "Firmware"; dataItem.uid: diagPage.serviceUid + "/FirmwareVersion" }
                    ListText { text: "Driver version"; dataItem.uid: diagPage.serviceUid + "/DriverVersion" }
                    ListText { text: "Protocol"; dataItem.uid: diagPage.serviceUid + "/Protocol/Id" }
                    ListText { text: "Output rating voltage"; dataItem.uid: diagPage.serviceUid + "/Ratings/OutputVoltage" }
                    ListText { text: "Output rating frequency"; dataItem.uid: diagPage.serviceUid + "/Settings/OutputFrequency" }
                    ListText { text: "Maximum CV charging time"; dataItem.uid: diagPage.serviceUid + "/Ratings/MaximumCvChargeTime"; preferredVisible: dataItem.valid }
                    ListText { text: "Grid rating voltage"; dataItem.uid: diagPage.serviceUid + "/Ratings/GridVoltage" }
                    ListText { text: "Grid rating current"; dataItem.uid: diagPage.serviceUid + "/Ratings/GridCurrent" }
                    ListText { text: "Output rating current"; dataItem.uid: diagPage.serviceUid + "/Ratings/OutputCurrent" }
                    ListText { text: "Output apparent power rating"; dataItem.uid: diagPage.serviceUid + "/Ratings/OutputApparentPower" }
                    ListText { text: "Output active power rating"; dataItem.uid: diagPage.serviceUid + "/Ratings/OutputActivePower" }
                    ListText { text: "Battery rating voltage"; dataItem.uid: diagPage.serviceUid + "/Ratings/BatteryVoltage" }
                    ListText { text: "Maximum parallel units"; dataItem.uid: diagPage.serviceUid + "/Ratings/MaximumParallelUnits" }
                    ListText { text: "Machine type"; dataItem.uid: diagPage.serviceUid + "/Ratings/MachineType" }
                    ListText { text: "Topology"; dataItem.uid: diagPage.serviceUid + "/Ratings/Topology" }
                    ListText { text: "Status bits"; dataItem.uid: diagPage.serviceUid + "/Protocol/StatusBits" }
                    ListText { text: "Extended status bits"; dataItem.uid: diagPage.serviceUid + "/Protocol/ExtendedStatusBits" }
                    ListText { text: "EEPROM version"; dataItem.uid: diagPage.serviceUid + "/Protocol/EepromVersion" }
                    ListText { text: "Battery voltage offset"; dataItem.uid: diagPage.serviceUid + "/Protocol/BatteryVoltageOffset10mV" }
                    ListText { text: "Total-current choices"; dataItem.uid: diagPage.serviceUid + "/Capabilities/ChargeCurrentLimits" }
                    ListText { text: "Utility-current choices"; dataItem.uid: diagPage.serviceUid + "/Capabilities/UtilityChargeCurrentLimits" }
                    ListText { text: "AC input values"; secondaryText: "Estimated, not measured" }
                }
            }
        }
    }
}
