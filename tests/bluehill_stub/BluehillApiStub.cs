// A stand-in for Bluehill.API.dll with the signatures the helper uses, as Bluehill_API.pdf (Revision B) and
// Bluehill.API.xml (4.43.31535) give them: only so that the tests can compile BluehillHelper.cs where Bluehill is not
// installed (test_helper.py). It does nothing; it is never shipped. When the helper uses more of the API, add it
// here with the manual's signature.
using System;
using System.Collections.Generic;
using System.Runtime.Serialization;
using System.ServiceModel;
using System.Threading.Tasks;

namespace Instron.Bluehill.API.BluehillAPI.Enums
{
    public enum EnumBluehillState { BluehillStarting, BluehillHome, SampleOpened, ReadyToStartTest, UnableToStartTest,
        PreSample, PreTest, Testing, TestEnded, PreCalculations, Calculating, PostCalculations, PostSpecimen,
        PostSample, CrossheadReturning, BluehillClosing, SampleClosed, SecurityLogInRequest }
    public enum EnumMessageDiagResult { None, Ok, Cancel, Abort, Retry, Ignore, Yes, No }
    public enum EnumMessageID { UncommonMessageID, SystemFileError, SaveSample }
    public enum EnumUnits { InvalidUnit, NoUnit, Percent, Seconds, Millimeters, Newtons, KiloNewtons }   // 463 at the PC
    public enum EnumStandardMeasurements { NonStandard, Displacement, Force, Strain2, Strain1, Time, AxialStrain,
        AxialDisplacement, Stress }
    public enum EnumResultsAndStatisticsTable { ResultsOnly, StatisticsOnly, ResultsAndStatistics }
    public enum EnumParamsString { SpecimenLabel, SpecimenNote1, SpecimenNote2, SpecimenNote3, SampleTextInput1,
        SpecimenTextInput1 }
    public enum EnumParamsBool { SpecimenExcludedState }
    public enum EnumParamsDimension { SpecimenWidth, SpecimenThickness, SpecimenLength, SpecimenTestRate1,
        TemperatureSetPoint1, GripTestPressure }
    public enum EnumParamsList { SpecimenChoiceInput1, SpecimenGeometry, SpecimenSpanRatio, SpecimenFixtureType }
    public enum EnumAPIErrors { NoError, SampleNotOpen, MethodNotOpen, SampleNotClosed, MethodNotClosed,
        ParameterIsReadOnly, SpecimenDoesNotExist, ChannelDoesNotExist, MethodDoesNotExist, SampleDoesNotExist,
        TestIsRunning, TestIsNotRunning, CrossheadNotMoving, InsufficientPrivileges, IncorrectValueType, FileNotFound,
        ChannelIsNotValid, MaxSpecimensExceeded, ParameterDoesNotExist, OptionNotAvailable, BluehillNotRunning,
        UnknownError }
}

namespace Instron.Bluehill.API.BluehillAPI.Helpers
{
    using Instron.Bluehill.API.BluehillAPI.Enums;
    using Instron.Bluehill.API.BluehillAPI.Interfaces;

    [DataContract]
    public class BluehillServiceFault
    {
        public EnumAPIErrors APIError { get; set; }
        public string Message { get; set; }
        public string InnerExceptionMessage { get; set; }
    }

    public class MeasurementInfo
    {
        public string MeasurementName { get; set; }
        public EnumUnits CurrentUnit { get; set; }
        public int ChannelID { get; set; }
        public EnumStandardMeasurements MeasurementType { get; set; }
    }

    public class ParameterListItemInfo
    {
        public int Index { get; set; }
        public string DisplayName { get; set; }
    }

    public class APIConnectionHelper      // the installed one has Dispose but is not IDisposable (DEVELOPMENT.md)
    {
        public Task<IBluehillAPIService> EstablishConnection(ICallback callback, int timeoutInSeconds = 30)
        { throw new NotImplementedException(); }
        public void Dispose() { }
    }
}

namespace Instron.Bluehill.API.BluehillAPI.Interfaces
{
    using Instron.Bluehill.API.BluehillAPI.Enums;
    using Instron.Bluehill.API.BluehillAPI.Helpers;

    public interface ICallback
    {
        void OnStateChanged(EnumBluehillState state);
        void OnBluehillClosing();
        EnumMessageDiagResult OnBluehillDialog(EnumMessageID messageID, string prompt,
                                               EnumMessageDiagResult defaultResponse);
        bool OnStatusLogEvent(int statusCode, string statusMessage);
    }

    public interface IBluehillAPIService
    {
        EnumBluehillState GetCurrentState();
        bool GetActivityLockedState();
        bool GetSecurityEnabledState();
        string GetCurrentUser();
        int GetNumberOfTestedSpecimens();
        int GetSpecimenUnderTest();
        bool GetTestEndCondition(int specimenIndex);
        string GetParameterString(EnumParamsString parameterID, int specimenIndex);
        bool GetParameterBool(EnumParamsBool parameterID, int specimenIndex);
        IList<MeasurementInfo> GetAvailableMeasurementsInfo();
        IList<MeasurementInfo> GetAvailablePhysicalMeasurementsInfo();
        Task<double> GetMeasurementData(string measurementName, EnumUnits unit);
        Task<object[][]> GetResultsAndStatisticsTableData(int tableNumber, EnumResultsAndStatisticsTable tableType);
        Task<object[][]> GetUnformattedResultsAndStatisticsTableData(int tableNumber,
                                                                     EnumResultsAndStatisticsTable tableType);
        Task<EnumAPIErrors> CreateSample(string methodFile);
        Task<EnumAPIErrors> ContinueSample(string sampleFile);
        Task<EnumAPIErrors> SaveSample(string filePath);
        Task<EnumAPIErrors> WaitForBluehillState(EnumBluehillState desiredState, int timeOutInSeconds);
        Task<EnumAPIErrors> BalanceMeasurement(string measurementName);
        double GetParameterDimension(EnumParamsDimension parameterID, int specimenIndex, EnumUnits units);
        Task<EnumAPIErrors> SetParameterDimension(EnumParamsDimension parameterID, int specimenIndex, EnumUnits units,
                                                  double value);
        Task<EnumAPIErrors> SetParameterString(EnumParamsString parameterID, int specimenIndex, string value);
        Task<EnumAPIErrors> SetParameterBool(EnumParamsBool parameterID, int specimenIndex, bool value);
        Task<EnumAPIErrors> SetParameterListSelectedValue(EnumParamsList parameterID, int specimenIndex, int value);
        ParameterListItemInfo GetParameterListSelectedItem(EnumParamsList parameterID, int specimenIndex);
        List<ParameterListItemInfo> GetParameterListItems(EnumParamsList parameterID);
    }
}
