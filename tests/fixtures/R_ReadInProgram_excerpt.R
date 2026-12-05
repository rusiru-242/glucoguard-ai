# Test fixture: structure mirrors the CDC R_ReadInProgramAllSurveys.R (NHIS block first).
##############
#NHIS VERSION#
##############
dsn <- read_fwf(file=srvyin,
                col_types = "ciiiiiiidd",
                fwf_cols(publicid = c(1,14),
                         eligstat = c(15,15),
                         mortstat = c(16,16),
                         wgt_new = c(27,34)
                ),
                na = c("", ".")
)

################
#NHANES VERSION#
################
dsn <- read_fwf(file=srvyin,
                col_types = "iiiiiiii",
                fwf_cols(seqn = c(1,6),
                         eligstat = c(15,15),
                         mortstat = c(16,16),
                         ucod_leading = c(17,19),
                         diabetes = c(20,20),
                         hyperten = c(21,21),
                         permth_int = c(43,45),
                         permth_exm = c(46,48)
                ),
                na = c("", ".")
)
