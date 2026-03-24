let confirmCallback = null;

function showConfirm(title, message, callback) {
    document.getElementById("confirmTitle").innerText = title;
    document.getElementById("confirmMessage").innerText = message;

    confirmCallback = callback;

    document.getElementById("confirmModal").style.display = "flex";
}

function closeConfirm() {
    document.getElementById("confirmModal").style.display = "none";
}

document.getElementById("confirmOk").onclick = function () {
    if (confirmCallback) confirmCallback();
    closeConfirm();
};